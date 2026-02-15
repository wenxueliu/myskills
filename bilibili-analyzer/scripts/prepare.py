#!/usr/bin/env python3
"""
Bilibili Video Analyzer - Prepare Script
Downloads video, extracts frames, and performs deduplication.
"""

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

import aiohttp
import aiofiles


def extract_bvid(url: str) -> Optional[str]:
    """Extract BV ID from various URL formats."""
    match = re.search(r'BV[a-zA-Z0-9]{10}', url)
    return match.group(0) if match else None


async def download_bilibili_video(url: str, output_path: str) -> bool:
    """Download video from Bilibili using API."""
    print(f"[INFO] Downloading video: {url}")

    try:
        # Extract BV ID from URL
        bvid = extract_bvid(url)
        if not bvid:
            print("[ERROR] Invalid Bilibili URL, cannot extract BV ID")
            return False
        print(f"[INFO] BV ID: {bvid}")

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://www.bilibili.com",
            "Accept": "application/json, text/plain, */*",
        }

        timeout = aiohttp.ClientTimeout(total=1800)  # 30 minutes

        async with aiohttp.ClientSession(headers=headers, timeout=timeout) as session:
            # Step 1: Get video info to obtain cid
            print("[INFO] Fetching video info...")
            info_url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"

            async with session.get(info_url) as response:
                info_data = await response.json()

            code = info_data.get("code")
            if code != 0:
                message = info_data.get("message", "Unknown error")
                print(f"[ERROR] Failed to get video info: {message}")
                return False

            data = info_data.get("data", {})
            title = data.get("title", "")
            cid = data.get("cid")
            print(f"[INFO] Title: {title}")
            print(f"[INFO] CID: {cid}")

            # Step 2: Get playback URL
            print("[INFO] Fetching playback URL...")
            play_url = f"https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}&qn=80&fnval=1"

            async with session.get(play_url) as response:
                play_data = await response.json()

            play_code = play_data.get("code")
            if play_code != 0:
                message = play_data.get("message", "Unknown error")
                print(f"[ERROR] Failed to get playback URL: {message}")
                return False

            play_data_result = play_data.get("data", {})
            durl = play_data_result.get("durl", [{}])[0]
            video_url = durl.get("url")
            size = durl.get("size", 0)

            print(f"[INFO] Video size: {size / 1024 / 1024:.1f} MB")

            # Step 3: Download video
            print("[INFO] Downloading video file...")

            download_headers = headers.copy()
            download_headers["Referer"] = f"https://www.bilibili.com/video/{bvid}"

            async with session.get(video_url, headers=download_headers) as response:
                response.raise_for_status()

                total_bytes = response.content_length or size
                if total_bytes <= 0:
                    total_bytes = size if size > 0 else 1

                total_read = 0
                last_progress = -1
                buffer_size = 81920

                async with aiofiles.open(output_path, 'wb') as f:
                    async for chunk in response.content.iter_chunked(buffer_size):
                        await f.write(chunk)
                        total_read += len(chunk)

                        progress = int(total_read * 100 / total_bytes)
                        if progress != last_progress and (progress % 10 == 0 or progress == 100):
                            print(f"[INFO] Progress: {progress}%")
                            last_progress = progress

                # Ensure 100% is shown
                if last_progress != 100:
                    print("[INFO] Progress: 100%")

        print(f"[OK] Video downloaded: {output_path}")
        return True

    except aiohttp.ClientError as e:
        print(f"[ERROR] Network error: {e}")
        return False
    except json.JSONDecodeError as e:
        print(f"[ERROR] Failed to parse API response: {e}")
        return False
    except Exception as e:
        print(f"[ERROR] Download failed: {e}")
        return False


def find_executable(*names: str) -> Optional[str]:
    """Find executable in system PATH."""
    # Check PATH environment variable
    path_env = os.environ.get("PATH", "")
    paths = path_env.split(os.pathsep)

    for name in names:
        for path in paths:
            try:
                full_path = os.path.join(path, name)
                if os.path.isfile(full_path):
                    return full_path
            except (OSError, ValueError):
                pass  # Ignore invalid paths

    # Common Windows paths
    if sys.platform == "win32":
        user_profile = os.environ.get("USERPROFILE", "")
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        common_paths = [
            r"C:\ffmpeg\bin",
            r"C:\Program Files\ffmpeg\bin",
            r"C:\tools\ffmpeg\bin",
            os.path.join(user_profile, "scoop", "shims"),
            os.path.join(local_app_data, "Microsoft", "WinGet", "Links"),
        ]

        for base_path in common_paths:
            for name in names:
                try:
                    full_path = os.path.join(base_path, name)
                    if os.path.isfile(full_path):
                        return full_path
                except (OSError, ValueError):
                    pass

    # Try where/which command
    try:
        cmd = "where" if sys.platform == "win32" else "which"
        result = subprocess.run(
            [cmd, names[0]],
            capture_output=True,
            text=True,
            timeout=5
        )
        output = result.stdout.strip()
        if output:
            first_line = output.split('\n')[0].strip()
            if os.path.isfile(first_line):
                return first_line
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        pass

    return None


async def extract_frames(video_path: str, output_dir: str, fps: float) -> bool:
    """Extract frames from video using FFmpeg."""
    print(f"[INFO] Extracting frames (fps={fps})")

    ffmpeg = find_executable("ffmpeg", "ffmpeg.exe")
    if not ffmpeg:
        print("[ERROR] ffmpeg not found!")
        print("        Windows: choco install ffmpeg / scoop install ffmpeg")
        print("        macOS: brew install ffmpeg")
        print("        Linux: sudo apt install ffmpeg")
        return False

    os.makedirs(output_dir, exist_ok=True)
    output_pattern = os.path.join(output_dir, "frame_%04d.jpg")

    try:
        print(f"[INFO] Running ffmpeg: {ffmpeg}")

        cmd = [
            ffmpeg,
            "-i", video_path,
            "-vf", f"fps={fps}",
            "-q:v", "2",
            "-y",
            output_pattern
        ]

        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )

        _, stderr = await process.communicate()

        if process.returncode != 0:
            stderr_text = stderr.decode('utf-8', errors='ignore')
            error_lines = stderr_text.split('\n')[-5:]
            print(f"[ERROR] Frame extraction failed (exit code {process.returncode}):")
            for line in error_lines:
                line = line.strip()
                if line:
                    print(f"        {line}")
            return False

        frame_count = len([f for f in os.listdir(output_dir) if f.startswith("frame_") and f.endswith(".jpg")])
        if frame_count == 0:
            print("[ERROR] No frames extracted. Check if video file is valid.")
            return False

        print(f"[OK] Frames extracted: {frame_count} images saved to {output_dir}/")
        return True

    except Exception as e:
        print(f"[ERROR] Frame extraction failed: {e}")
        return False


async def calculate_frame_similarity(ffmpeg: str, file1: str, file2: str) -> float:
    """Calculate similarity between two frames using FFmpeg PSNR."""
    try:
        cmd = [
            ffmpeg,
            "-i", file1,
            "-i", file2,
            "-lavfi", "psnr",
            "-f", "null",
            "-"
        ]

        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )

        _, stderr = await process.communicate()
        stderr_text = stderr.decode('utf-8', errors='ignore')

        # Parse PSNR value from output
        # Format: [Parsed_psnr_0 @ ...] PSNR y:XX.XX u:XX.XX v:XX.XX average:XX.XX min:XX.XX max:XX.XX
        match = re.search(r'average:(\d+\.?\d*)', stderr_text, re.IGNORECASE)
        if match:
            psnr = float(match.group(1))

            # Convert PSNR to similarity percentage
            if psnr > 100:
                return 1.0  # Identical or near-identical
            if psnr > 40:
                return 0.95 + (psnr - 40) * 0.001
            if psnr > 30:
                return 0.80 + (psnr - 30) * 0.015
            if psnr > 20:
                return 0.50 + (psnr - 20) * 0.03
            return psnr * 0.025

        # Fallback: use SSIM if PSNR parsing fails
        return await calculate_ssim(ffmpeg, file1, file2)

    except Exception:
        return 0.0


async def calculate_ssim(ffmpeg: str, file1: str, file2: str) -> float:
    """Calculate SSIM between two frames using FFmpeg."""
    try:
        cmd = [
            ffmpeg,
            "-i", file1,
            "-i", file2,
            "-lavfi", "ssim",
            "-f", "null",
            "-"
        ]

        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )

        _, stderr = await process.communicate()
        stderr_text = stderr.decode('utf-8', errors='ignore')

        # Parse SSIM value: All:0.XXXXX
        match = re.search(r'All:(\d+\.?\d*)', stderr_text, re.IGNORECASE)
        if match:
            return float(match.group(1))

        return 0.0

    except Exception:
        return 0.0


async def deduplicate_frames(images_dir: str, threshold: float) -> None:
    """Deduplicate similar frames."""
    print(f"[INFO] Deduplicating similar frames (threshold: {threshold:.0%})...")

    files = sorted([f for f in os.listdir(images_dir) if f.startswith("frame_") and f.endswith(".jpg")])
    files = [os.path.join(images_dir, f) for f in files]

    if len(files) < 2:
        print("[INFO] Not enough frames to deduplicate")
        return

    to_delete = []
    ffmpeg = find_executable("ffmpeg", "ffmpeg.exe")

    if not ffmpeg:
        print("[WARN] ffmpeg not found, skipping deduplication")
        return

    # Compare consecutive frames only (not cross-frame comparison)
    for i in range(len(files) - 1):
        current = files[i]
        next_file = files[i + 1]

        # Skip if current frame is already marked for deletion
        if current in to_delete:
            continue

        similarity = await calculate_frame_similarity(ffmpeg, current, next_file)

        if similarity >= threshold:
            # Keep the first frame, mark the next one for deletion
            to_delete.append(next_file)

    # Delete similar frames
    for file in to_delete:
        try:
            os.remove(file)
        except OSError:
            pass

    # Renumber remaining frames
    remaining_files = sorted([f for f in os.listdir(images_dir) if f.startswith("frame_") and f.endswith(".jpg")])
    remaining_files = [os.path.join(images_dir, f) for f in remaining_files]

    # First pass: rename to temp names
    for i, file in enumerate(remaining_files):
        new_name = os.path.join(images_dir, f"frame_{i + 1:04d}.jpg")
        if file != new_name:
            temp_name = os.path.join(images_dir, f"temp_{i + 1:04d}.jpg")
            shutil.move(file, temp_name)

    # Second pass: rename temp files to final names
    temp_files = sorted([f for f in os.listdir(images_dir) if f.startswith("temp_") and f.endswith(".jpg")])
    temp_files = [os.path.join(images_dir, f) for f in temp_files]

    for i, file in enumerate(temp_files):
        final_name = os.path.join(images_dir, f"frame_{i + 1:04d}.jpg")
        shutil.move(file, final_name)

    final_count = len([f for f in os.listdir(images_dir) if f.startswith("frame_") and f.endswith(".jpg")])
    print(f"[OK] Deduplication complete: {len(files)} -> {final_count} frames (removed {len(to_delete)} similar frames)")


def print_help() -> None:
    """Print help message."""
    print("""
Bilibili Video Analyzer - Prepare Script

Usage:
  python prepare.py <url> [options]

Arguments:
  url                    Bilibili video URL (required)

Options:
  -o, --output <dir>     Output directory (default: current)
  --fps <value>          Frames per second (default: 1.0)
  --similarity <value>   Similarity threshold for deduplication (default: 0.80)
  --no-dedup             Disable frame deduplication
  --video-only           Only download video, skip frame extraction
  --frames-only          Only extract frames (requires existing video.mp4)
  -h, --help             Show this help

Examples:
  python prepare.py "https://www.bilibili.com/video/BV1xx411c7mD"
  python prepare.py "https://www.bilibili.com/video/BV1xx411c7mD" --fps 0.5
  python prepare.py "https://www.bilibili.com/video/BV1xx411c7mD" -o ./output
  python prepare.py "https://www.bilibili.com/video/BV1xx411c7mD" --similarity 0.85
  python prepare.py "https://www.bilibili.com/video/BV1xx411c7mD" --no-dedup

Deduplication:
  Consecutive frames with similarity >= threshold will be deduplicated.
  Only compares adjacent frames (not cross-frame comparison).
  Uses ffmpeg SSIM/PSNR for accurate similarity calculation.

Requirements:
  - Python 3.7+
  - ffmpeg: https://ffmpeg.org/download.html
  - pip install aiohttp aiofiles
""")


async def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Bilibili Video Analyzer - Prepare Script",
        add_help=False
    )
    parser.add_argument("url", nargs="?", help="Bilibili video URL")
    parser.add_argument("-o", "--output", default=".", help="Output directory")
    parser.add_argument("--fps", type=float, default=1.0, help="Frames per second")
    parser.add_argument("--similarity", type=float, default=0.80, help="Similarity threshold")
    parser.add_argument("--no-dedup", action="store_true", help="Disable deduplication")
    parser.add_argument("--video-only", action="store_true", help="Only download video")
    parser.add_argument("--frames-only", action="store_true", help="Only extract frames")
    parser.add_argument("-h", "--help", action="store_true", help="Show help")

    args = parser.parse_args()

    if args.help or not args.url:
        print_help()
        return 0 if args.help else 1

    url = args.url
    output_dir = args.output
    fps = args.fps
    similarity_threshold = args.similarity
    video_only = args.video_only
    frames_only = args.frames_only
    no_dedup = args.no_dedup

    video_path = os.path.join(output_dir, "video.mp4")
    images_dir = os.path.join(output_dir, "images")

    # Create output directory
    os.makedirs(output_dir, exist_ok=True)

    print("=" * 50)
    print("Bilibili Video Analyzer - Prepare Script")
    print("=" * 50)
    print(f"URL: {url}")
    print(f"Output: {output_dir}")
    print(f"FPS: {fps}")
    print(f"Similarity Threshold: {similarity_threshold:.0%}")
    print(f"Deduplication: {'Disabled' if no_dedup else 'Enabled'}")
    print("=" * 50)

    # Download video
    if not frames_only:
        if not await download_bilibili_video(url, video_path):
            return 1

    # Extract frames
    if not video_only:
        if not os.path.isfile(video_path):
            print(f"[ERROR] Video file not found: {video_path}")
            return 1

        if not await extract_frames(video_path, images_dir, fps):
            return 1

        # Deduplicate similar frames
        if not no_dedup:
            await deduplicate_frames(images_dir, similarity_threshold)

    print()
    print("=" * 50)
    print("[OK] Done!")
    print(f"  Video: {video_path}")
    print(f"  Images: {images_dir}/")
    print("=" * 50)

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
