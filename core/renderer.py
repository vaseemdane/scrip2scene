"""
core/renderer.py
================
Async renderer for Manim with progress tracking and improved reliability.
"""

import asyncio
import subprocess
import os
from pathlib import Path
from typing import Optional, Callable
import logging
import re

logger = logging.getLogger(__name__)


class AsyncRenderer:
    """Asynchronous Manim renderer with progress tracking"""

    def __init__(self, timeout: int = 180):
        self.timeout = timeout
        self.quality_flags = {
            "preview": ["-pql", "--disable_caching"],
            "low": ["-pql", "--format=mp4"],
            "medium": ["-pqm", "--format=mp4"],
            "high": ["-pqh", "--format=mp4"],
            "4k": ["-pqk", "--format=mp4"],
        }

    async def render(
        self,
        script_path: str,
        scene_class: str,
        quality: str = "preview",
        progress_callback: Optional[Callable[[float], None]] = None,
    ) -> Optional[str]:
        """
        Render a Manim script asynchronously.

        Args:
            script_path: Path to the Python script.
            scene_class: Name of the Scene class to render.
            quality: Render quality level.
            progress_callback: Optional callback for progress updates.

        Returns:
            Path to rendered video or None if failed.
        """
        try:
            # Setup environment and ensure media folders exist
            self._setup_environment()

            # Build command
            flags = self.quality_flags.get(quality, self.quality_flags["preview"])
            cmd = ["manim"] + flags + [script_path, scene_class]
            logger.info(f"Rendering command: {' '.join(cmd)}")

            # Launch process
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=os.environ.copy(),
            )

            stderr_output = []

            async def read_stderr():
                """Read and log stderr lines continuously."""
                while True:
                    line = await process.stderr.readline()
                    if not line:
                        break
                    decoded = line.decode(errors="ignore").strip()
                    stderr_output.append(decoded)
                    logger.debug(decoded)

                    # Progress extraction
                    if progress_callback:
                        progress = self._parse_progress(decoded)
                        if progress is not None:
                            progress_callback(progress)

            stderr_task = asyncio.create_task(read_stderr())

            # Wait for completion with timeout
            try:
                await asyncio.wait_for(process.wait(), timeout=self.timeout)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                logger.error("Render timeout: Process killed due to exceeding time limit")
                return None

            # Ensure stderr is fully read
            await stderr_task

            # Handle exit code
            if process.returncode == 0:
                video_path = self._find_video(script_path, scene_class)
                if video_path:
                    logger.info(f"✅ Render successful: {video_path}")
                    return video_path
                else:
                    logger.warning("Render completed, but video file not found")
                    return None
            else:
                err_snippet = "\n".join(stderr_output[-20:])
                logger.error(f"Render failed with exit code {process.returncode}:\n{err_snippet}")
                return None

        except FileNotFoundError:
            logger.error("❌ 'manim' command not found. Ensure Manim CE is installed and on PATH.")
            return None
        except Exception as e:
            logger.exception(f"Unexpected render error: {e}")
            return None

    def _setup_environment(self):
        """Setup Manim environment variables and ensure output directories."""
        os.environ["MANIM_DISABLE_CACHING"] = "0"
        os.environ["MANIM_OUTPUT_DIR"] = "./media"
        os.environ["MANIM_VIDEO_DIR"] = "./media/videos"
        Path("./media/videos").mkdir(parents=True, exist_ok=True)
        Path("./media/images").mkdir(parents=True, exist_ok=True)

    def _parse_progress(self, line: str) -> Optional[float]:
        """Parse progress percentage from Manim output lines."""
        match = re.search(r"(\d+)%", line)
        if match:
            return float(match.group(1)) / 100.0
        return None

    def _find_video(self, script_path: str, scene_class: str) -> Optional[str]:
        """Find the rendered video file in Manim output directory."""
        script_name = Path(script_path).stem
        video_dir = Path("./media/videos") / script_name

        # Direct search in standard Manim folder structure
        if video_dir.exists():
            for quality_dir in sorted(video_dir.iterdir(), key=lambda d: d.stat().st_mtime, reverse=True):
                if quality_dir.is_dir():
                    video_file = quality_dir / f"{scene_class}.mp4"
                    if video_file.exists():
                        return str(video_file)

        # Fallback: search for latest MP4 file
        video_dir = Path("./media/videos")
        if video_dir.exists():
            mp4_files = list(video_dir.rglob("*.mp4"))
            if mp4_files:
                latest = max(mp4_files, key=lambda p: p.stat().st_mtime)
                return str(latest)

        return None

    def render_sync(self, script_path: str, scene_class: str, quality: str = "preview") -> Optional[str]:
        """Synchronous wrapper that handles nested event loops safely."""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # For environments like Jupyter/Streamlit
                return loop.run_until_complete(self.render(script_path, scene_class, quality))
            else:
                return asyncio.run(self.render(script_path, scene_class, quality))
        except RuntimeError:
            # If event loop is already closed
            new_loop = asyncio.new_event_loop()
            asyncio.set_event_loop(new_loop)
            return new_loop.run_until_complete(self.render(script_path, scene_class, quality))
