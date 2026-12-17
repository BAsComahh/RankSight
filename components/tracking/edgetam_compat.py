"""Pinned EdgeTAM model compatibility, placement and per-forward acceleration."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from typing import TYPE_CHECKING, Any, Iterator

from components.torch_runtime import resolve_device

if TYPE_CHECKING:
    from transformers import EdgeTamVideoConfig, EdgeTamVideoModel


def video_model_class() -> type[EdgeTamVideoModel]:
    from transformers import EdgeTamVideoModel

    if not all(callable(getattr(EdgeTamVideoModel, name, None)) for name in (
            "_use_mask_as_output", "_prepare_vision_features", "_gather_memory_frame_outputs", "_get_object_pointers")):
        raise ValueError("Unsupported Transformers EdgeTAM model layout")

    class EdgeTamVideoModelWithMaskScores(EdgeTamVideoModel):
        def _use_mask_as_output(self, *args, **kwargs):
            output = super()._use_mask_as_output(*args, **kwargs)
            scores = output.object_score_logits
            # HF 5.18 mask prompts omit the object axis used by decoder scores.
            if scores.ndim == 2 and scores.shape[-1] == 1:
                output.object_score_logits = scores.unsqueeze(-1)
            elif scores.ndim != 3 or scores.shape[-2:] != (1, 1):
                raise RuntimeError(f"Unsupported EdgeTAM mask score shape: {tuple(scores.shape)}")
            return output

    return EdgeTamVideoModelWithMaskScores


def offline_config(config_data: dict) -> EdgeTamVideoConfig:
    from transformers import EdgeTamVideoConfig

    # HF 5.18 creates default vision configs while formatting repr(), causing
    # an unwanted Hub lookup. The checkpoint supplies its complete config.
    config_data["has_no_defaults_at_init"] = True
    config_data["vision_config"]["has_no_defaults_at_init"] = True
    return EdgeTamVideoConfig.from_dict(config_data)


def state_device(device: Any) -> Any:
    target = resolve_device(device)
    return target if _ENABLE_CUDA_GPU_STATE and target.type == "cuda" else "cpu"


def accelerated(model: EdgeTamVideoModel) -> bool:
    return getattr(model, "_edgetam_cuda_accel_installed", False)


@contextmanager
def inference_context(model: EdgeTamVideoModel, device: Any) -> Iterator[None]:
    """One forward only. Shared weights must never reuse cached features across sessions."""
    import torch
    from torch.nn.attention import SDPBackend, sdpa_kernel

    attn_ctx = (
        sdpa_kernel([SDPBackend.MATH])
        if device is not None and torch.cuda.is_available() and torch.device(device).type == "cuda"
        else nullcontext()
    )
    layer0_cache = {} if accelerated(model) else None
    if layer0_cache is not None:
        model._edgetam_layer0_cache = layer0_cache
    try:
        with torch.inference_mode(), attn_ctx:
            yield
    finally:
        if layer0_cache is not None:
            layer0_cache.clear()
            model._edgetam_layer0_cache = None


# Controlled CUDA/HIP acceleration toggles for Transformers 5.18.0 EdgeTAM:
# - _ENABLE_CUDA_FAST_ATTENTION: local FP16 autocast + SDPA backend selection on
#   memory_attention & spatial_perceiver (zero Conv2d layers) plus per-_infer()
#   Layer-0 self-attention caching across objects on the same frame.
# - _ENABLE_CUDA_GPU_STATE: keep prune-bounded session memory on the active GPU
#   instead of synchronous CPU<->GPU transfers on every frame.
_ENABLE_CUDA_FAST_ATTENTION = True
_ENABLE_CUDA_GPU_STATE = True


def install_cuda_attention_accel(model: EdgeTamVideoModel) -> bool:
    """Wrap Transformers 5.18.0 memory_attention & spatial_perceiver for CUDA/HIP."""
    if not _ENABLE_CUDA_FAST_ATTENTION or accelerated(model):
        return False
    ma = getattr(model, "memory_attention", None)
    sp = getattr(model, "spatial_perceiver", None)
    layers = getattr(ma, "layers", None) if ma is not None else None
    if ma is None or sp is None or not layers:
        raise ValueError('Unsupported EdgeTAM attention layout')
    layer0 = layers[0]
    required_ma = ("rotary_emb", "position_ids", "position_ids_k", "layer_norm")
    required_l0 = ("layer_norm1", "self_attn", "dropout1", "layer_norm2", "cross_attn_image",
                   "dropout2", "layer_norm3", "mlp", "dropout3")
    if not (all(hasattr(ma, attr) for attr in required_ma) and all(hasattr(layer0, attr) for attr in required_l0)):
        raise ValueError('Unsupported EdgeTAM Layer-0 layout')

    import torch
    from torch.nn.attention import SDPBackend, sdpa_kernel

    orig_ma_forward = ma.forward
    orig_sp_forward = sp.forward
    fast_backends = [SDPBackend.EFFICIENT_ATTENTION, SDPBackend.FLASH_ATTENTION, SDPBackend.MATH]
    model._edgetam_layer0_cache = None

    def fast_ma_forward(
        current_vision_features,
        memory,
        current_vision_position_embeddings=None,
        memory_posision_embeddings=None,
        num_object_pointer_tokens=0,
        num_spatial_memory_tokens=-1,
    ):
        if not current_vision_features.is_cuda:
            return orig_ma_forward(
                current_vision_features=current_vision_features,
                memory=memory,
                current_vision_position_embeddings=current_vision_position_embeddings,
                memory_posision_embeddings=memory_posision_embeddings,
                num_object_pointer_tokens=num_object_pointer_tokens,
                num_spatial_memory_tokens=num_spatial_memory_tokens,
            )
        with torch.autocast("cuda", dtype=torch.float16), sdpa_kernel(fast_backends):
            cache = getattr(model, "_edgetam_layer0_cache", None)
            if (
                cache is None
                or current_vision_features.ndim != 3
                or current_vision_features.shape[1] != 1
            ):
                return orig_ma_forward(
                    current_vision_features=current_vision_features,
                    memory=memory,
                    current_vision_position_embeddings=current_vision_position_embeddings,
                    memory_posision_embeddings=memory_posision_embeddings,
                    num_object_pointer_tokens=num_object_pointer_tokens,
                    num_spatial_memory_tokens=num_spatial_memory_tokens,
                ).float()

            key = (
                id(current_vision_features),
                current_vision_features.data_ptr(),
                tuple(current_vision_features.shape),
                id(current_vision_position_embeddings),
                current_vision_position_embeddings.data_ptr()
                if current_vision_position_embeddings is not None
                else 0,
            )
            cached = cache.get(key)
            if cached is None:
                cache.clear()
                out0 = current_vision_features
                if current_vision_position_embeddings is not None:
                    out0 = out0 + 0.1 * current_vision_position_embeddings
                out0 = out0.transpose(0, 1)
                rope_pe = ma.rotary_emb(out0, ma.position_ids)
                rope_pe_k = ma.rotary_emb(out0, ma.position_ids_k)
                q0 = out0.unsqueeze(1) if out0.ndim == 3 else out0
                first_layer = ma.layers[0]
                q_norm = first_layer.layer_norm1(q0)
                q_sa, _ = first_layer.self_attn(
                    query=q_norm, key=q_norm, value=q_norm, position_embeddings=rope_pe,
                )
                q_after_sa = q0 + first_layer.dropout1(q_sa)
                q_ln2 = first_layer.layer_norm2(q_after_sa)
                cached = (q_after_sa, q_ln2, rope_pe, rope_pe_k)
                cache[key] = cached
            q_after_sa, q_ln2, rope_pe, rope_pe_k = cached
            mem = memory.transpose(0, 1).unsqueeze(1)
            mem_pe = (
                memory_posision_embeddings.transpose(0, 1).unsqueeze(1)
                if memory_posision_embeddings is not None
                else None
            )
            first_layer = ma.layers[0]
            q_ca, _ = first_layer.cross_attn_image(
                query=q_ln2,
                key=mem if mem_pe is None else mem + mem_pe,
                value=mem,
                position_embeddings=rope_pe,
                position_embeddings_k=rope_pe_k,
                num_k_exclude_rope=num_object_pointer_tokens,
                rope_k_repeat=num_spatial_memory_tokens,
            )
            queries = q_after_sa + first_layer.dropout2(q_ca)
            output = queries + first_layer.dropout3(first_layer.mlp(first_layer.layer_norm3(queries)))
            for layer in ma.layers[1:]:
                output = layer(
                    queries=output,
                    keys=mem,
                    key_point_embedding=mem_pe,
                    rope_position_embeddings=rope_pe,
                    rope_position_embeddings_k=rope_pe_k,
                    num_k_exclude_rope=num_object_pointer_tokens,
                    rope_k_repeat=num_spatial_memory_tokens,
                )
            return ma.layer_norm(output).transpose(0, 1).float()

    def fast_sp_forward(hidden_states, positional_encoding=None):
        if not hidden_states.is_cuda:
            return orig_sp_forward(hidden_states, positional_encoding)
        with torch.autocast("cuda", dtype=torch.float16), sdpa_kernel(fast_backends):
            latents, pos = orig_sp_forward(hidden_states, positional_encoding)
            return latents.float(), (pos.float() if pos is not None else None)

    ma.forward = fast_ma_forward
    sp.forward = fast_sp_forward
    model._edgetam_cuda_accel_installed = True
    return True
