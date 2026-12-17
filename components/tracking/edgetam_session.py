"""Row-level access to the pinned Sam2VideoInferenceSession used by EdgeTAM."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from .edgetam_compat import state_device
from .hf_session import configure_video_session

if TYPE_CHECKING:
    from transformers import Sam2VideoProcessor
    from transformers.models.sam2_video.modeling_sam2_video import Sam2VideoInferenceSession as Session


_ABSENT = object()


def new_session(processor: Sam2VideoProcessor, device: Any, *, dtype: Any, cache_size: int = 1) -> Session:
    session = processor.init_video_session(
        inference_device=device, inference_state_device=state_device(device), video_storage_device="cpu",
        processing_device="cpu", dtype=dtype, max_vision_features_cache_size=cache_size,
    )
    return configure_video_session(session, device, edge=True)


def reset_session(session: Session) -> None:
    if session.processed_frames is not None:
        session.processed_frames.clear()
    session.reset_inference_session()


def pending_inputs(session: Session) -> list[int]:
    return list(session.obj_with_new_inputs)


def restore_pending(session: Session, pending: list[int]) -> None:
    session.obj_with_new_inputs = pending


def set_active_rows(session: Session, old: list[int], ids: list[int], restore: dict) -> dict:
    """Reindex only dictionaries. Tensor ownership stays with the original rows."""
    indices = dict(enumerate(old))
    by_id = {obj: i for i, obj in indices.items()}
    stores = ("point_inputs_per_obj", "mask_inputs_per_obj", "output_dict_per_obj", "frames_tracked_per_obj")
    if (len(by_id) != len(old) or session.obj_ids != old or session._obj_id_to_idx != by_id
            or session._obj_idx_to_id != indices or list(session._obj_id_to_idx) != old
            or not set(session.obj_with_new_inputs).issubset(by_id) or restore.keys() & by_id.keys()
            or any(getattr(session, name).keys() != indices.keys() for name in stores)):
        raise ValueError("Inconsistent EdgeTAM session indices")
    if ids == old and not restore:
        return {}
    removed = {obj: {name: getattr(session, name)[by_id[obj]] for name in stores}
               for obj in old if obj not in ids}
    replacements = {name: {i: restore[obj][name] if obj in restore else getattr(session, name)[by_id[obj]]
                           for i, obj in enumerate(ids)} for name in stores}
    pending = [obj for obj in session.obj_with_new_inputs if obj in ids]
    replacements.update(_obj_id_to_idx={obj: i for i, obj in enumerate(ids)},
                        _obj_idx_to_id=dict(enumerate(ids)), obj_ids=list(ids), obj_with_new_inputs=pending)
    vars(session).update(replacements)
    return removed


def evict_non_cond(session: Session, obj: int, index: int, *, frozen_conflict: bool = False) -> str | None:
    """Return a refusal reason or remove one entry. Only the existing T16 veto overrides duplicate protection."""
    row = session._obj_id_to_idx.get(obj)
    if row is None:
        return "unknown_object"
    outputs = session.output_dict_per_obj[row]
    if not frozen_conflict and index in outputs["cond_frame_outputs"]:
        return "conditioning_frame"
    if outputs["non_cond_frame_outputs"].pop(index, _ABSENT) is _ABSENT:
        return "missing_non_cond"
    return None


def _restore_frame_entries(entries: list, index: int) -> None:
    for records, value in entries:
        if value is _ABSENT:
            records.pop(index, None)
        else:
            records[index] = value


def freeze_object_memories(session: Session, object_ids: Iterable[int], index: int) -> None:
    """Keep post-conditioning memories at the same relative offsets on a skipped decode."""
    for obj in object_ids:
        obj_idx = session._obj_id_to_idx[obj]
        od = session.output_dict_per_obj.get(obj_idx)
        if od is None:
            continue
        latest_cond = max(od.get("cond_frame_outputs", ()), default=-1)
        non_cond = od.get("non_cond_frame_outputs")
        if not non_cond:
            continue
        shifted = {}
        for k, entry in non_cond.items():
            if k > latest_cond:
                assert k < index, f"Unexpected EdgeTAM memory index {k} for frame {index}"
                entry.pop("pred_masks", None)
                entry.pop("high_res_masks", None)
                k += 1
            shifted[k] = entry
        od["non_cond_frame_outputs"] = shifted


def _wake_checkpoint(session: Session, advancing: bool) -> list[tuple[dict, dict]]:
    """Keep references to HF state a provisional append/streamed forward can overwrite."""
    records = [session.cache._vision_features]
    if session.processed_frames is not None:
        records.append(session.processed_frames)
    if advancing:
        # A later-frame edit also prunes earlier memory and prompts. Keep dictionary
        # entries by reference, including the tensors; a same-frame edit skips pruning.
        for idx, outputs in session.output_dict_per_obj.items():
            records.extend((session.frames_tracked_per_obj[idx], session.point_inputs_per_obj[idx],
                            session.mask_inputs_per_obj[idx]))
            for history in outputs.values():
                records.append(history)
                records.extend(history.values())
    return [(record, record.copy()) for record in records]


class MaskEdit:
    """Reference-only rollback for a provisional HF append or a same-frame edit."""

    def __init__(self, session: Session, object_id: int, index: int, *, same_frame: bool,
                 new_object: bool, wake: bool):
        self.session, self.object_id, self.index = session, object_id, index
        self.same_frame, self.wake = same_frame, wake
        self.row = None if new_object else session._obj_id_to_idx[object_id]
        self.unrelated, self.target = {}, []
        if wake:
            self.checkpoint = _wake_checkpoint(session, advancing=not same_frame)
            self.images, self.ids, self.inputs = session.processed_frames, session.obj_ids, session.obj_with_new_inputs
        if same_frame:
            self.pending = pending_inputs(session)
            for obj, row in session._obj_id_to_idx.items():
                outputs = session.output_dict_per_obj[row]
                records = [outputs["non_cond_frame_outputs"], session.frames_tracked_per_obj[row]]
                if obj == object_id:
                    records.extend((outputs["cond_frame_outputs"], session.mask_inputs_per_obj[row],
                                    session.point_inputs_per_obj[row]))
                    self.target = [(r, r.get(index, _ABSENT)) for r in records]
                else:
                    self.unrelated[obj] = [(r, r.get(index, _ABSENT)) for r in records]

    @contextmanager
    def forward(self, memory_presence_preserved: dict | None) -> Iterator[None]:
        try:
            if self.row is not None:
                self.session.frames_tracked_per_obj[self.row].pop(self.index, None)
                self.session.output_dict_per_obj[self.row]["non_cond_frame_outputs"].pop(self.index, None)
            yield
        finally:
            for obj, entries in self.unrelated.items():
                _restore_frame_entries(entries, self.index)
                if memory_presence_preserved is not None:
                    non_cond, previous = entries[0]
                    memory_presence_preserved[str(obj)] = (self.index in non_cond) == (previous is not _ABSENT)

    def finish_same_frame(self) -> None:
        self.session.obj_with_new_inputs = [obj for obj in self.pending if obj != self.object_id]

    def rollback(self) -> None:
        session = self.session
        if self.row is None and self.object_id in session._obj_id_to_idx:
            # HF 5.18 has no remove-object API. Undo just the appended slot.
            row = session._obj_id_to_idx.pop(self.object_id)
            session._obj_idx_to_id.pop(row, None)
            session.obj_ids = self.ids if self.wake else list(session._obj_id_to_idx)
            if self.object_id in session.obj_with_new_inputs:
                session.obj_with_new_inputs.remove(self.object_id)
            for records in (session.point_inputs_per_obj, session.mask_inputs_per_obj,
                            session.output_dict_per_obj, session.frames_tracked_per_obj):
                records.pop(row, None)
        elif self.same_frame:
            _restore_frame_entries(self.target, self.index)
        if self.same_frame:
            session.obj_with_new_inputs = self.pending
            for entries in self.unrelated.values():
                _restore_frame_entries(entries, self.index)
        if self.wake:
            for record, snapshot in self.checkpoint:
                record.clear()
                record.update(snapshot)
            session.processed_frames = self.images
            session.obj_with_new_inputs = self.inputs
