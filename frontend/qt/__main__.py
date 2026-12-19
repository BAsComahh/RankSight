"""Run the Qt match console for registration, live playback and replay."""
import sys

from application.app import MatchApplication
from frontend.arguments import match_options, video_parser


def main():
    parser = video_parser(__doc__)
    parser.add_argument("--offline", type=str, help="Read-only portable offline result directory")
    parser.add_argument("--audience", action="store_true", help="Open the read-only audience window")
    args = parser.parse_args()
    if args.offline and args.registration_archive is not None:
        parser.error("--offline uses the saved result roster and cannot be combined with --registration")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        from PySide6.QtGui import QGuiApplication
        from .window import create_window, destroy_window
    except ModuleNotFoundError as error:
        parser.error(f"{error}. Install project dependencies with python -m pip install -r requirements.txt.")
    try:
        app = QGuiApplication(sys.argv[:1])
        result = vars(args).pop("offline")
        audience = vars(args).pop("audience")
        if result:
            from application.offline_view import OfflineViewer

            match = OfflineViewer(args.video, result)
        else:
            match = MatchApplication(args.video, **match_options(args))
        engine, bridge = create_window(app, match, preview_width=args.preview_width, open_audience=audience)
        try:
            return app.exec()
        finally:
            destroy_window(engine, bridge)
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
