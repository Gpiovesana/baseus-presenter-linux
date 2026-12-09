"""Frozen entry point; dispatch multiprocessing before importing Qt or audio."""
import multiprocessing


if __name__ == '__main__':
    multiprocessing.freeze_support()
    from app.appimage_runtime import prepare_runtime
    prepare_runtime()
    from baseus_app import main
    main()
