# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This is a B站 (Bilibili) video analysis tool that automatically downloads videos, extracts frames, and generates detailed documentation or tutorials using AI analysis. The tool consists of a C# preparation script and a workflow for analyzing video content.

## Core Architecture

The system has two main phases:

1. **Preparation Phase** (`scripts/prepare.cs`): Downloads video and extracts frames
2. **Analysis Phase**: Uses AI to analyze frames and generate documentation

### Preparation Script (C#)

The `scripts/prepare.cs` script is a .NET 10 single-file executable that:
- Downloads Bilibili videos using Bilibili's official API
- Extracts frames using FFmpeg
- Performs frame deduplication using SSIM/PSNR similarity algorithms
- Only compares **adjacent frames** (not cross-frame comparison)

**Key implementation details:**
- BV ID extraction using regex pattern `BV[a-zA-Z0-9]{10}`
- HTTP client with proper headers (User-Agent, Referer) to avoid anti-scraping
- Uses Bilibili API endpoints:
  - `GET https://api.bilibili.com/x/web-interface/view?bvid={bvid}` - Get video info and CID
  - `GET https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}&qn=80&fnval=1` - Get playback URL
- FFmpeg integration for frame extraction and similarity calculation
- Frame deduplication logic: compares consecutive frames, removes the later frame if similarity >= threshold

### Analysis Workflow

The analysis phase uses Claude Code's Task tool to parallelize frame analysis:

**Batch size calculation** (based on total frames):
- ≤30 frames: 1 batch
- ≤60 frames: 2 batches
- ≤120 frames: 3 batches
- ≤200 frames: 4 batches
- 200+ frames: 5 batches

**Documentation generation principles** (critical):
- Reorganize content by topic, NOT chronological timeline
- Every image must accurately match its surrounding content
- Image format: `![frame_xxxx: accurate description](./images/frame_xxxx.jpg)`
- Code blocks must source from actual frames: `<!-- from frame_xxxx -->`
- Never fabricate code or content

## Running the Tool

### Basic Usage

```bash
# Download video and extract frames
dotnet run scripts/prepare.cs "<Bilibili URL>" -o <output_dir>

# Examples
dotnet run scripts/prepare.cs "https://www.bilibili.com/video/BV1xx411c7mD" -o ./output

# For longer videos, reduce frame rate
dotnet run scripts/prepare.cs "https://www.bilibili.com/video/BV1xx411c7mD" -o ./output --fps 0.5
```

### Key Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `url` | Bilibili video URL (required) | - |
| `-o, --output` | Output directory | Current directory |
| `--fps` | Frames per second to extract | 1.0 |
| `--similarity` | Similarity threshold for deduplication (0-1) | 0.80 |
| `--no-dedup` | Disable frame deduplication | false |
| `--video-only` | Only download video, skip frame extraction | false |
| `--frames-only` | Only extract frames (requires existing video.mp4) | false |

### Frame Rate Guidelines

- Short videos (<10 min): `--fps 1`
- Medium videos (10-30 min): `--fps 0.5`
- Long videos (>30 min): `--fps 0.2`

## Output Structure

```
<output_dir>/
├── video.mp4           # Downloaded video
└── images/             # Extracted frames
    ├── frame_0001.jpg
    ├── frame_0002.jpg
    └── ...
```

## Dependencies

**Required:**
- **.NET 10 SDK**: For running the C# script
- **FFmpeg**: For video frame extraction and similarity calculation

**Installing FFmpeg:**
- Windows: `choco install ffmpeg` or `scoop install ffmpeg`
- macOS: `brew install ffmpeg`
- Linux: `sudo apt install ffmpeg`

**Installing .NET 10:**
- Download from: https://dotnet.microsoft.com/download/dotnet/10.0
- Verify: `dotnet --version`

## Frame Deduplication Algorithm

The deduplication process:
1. Compares only **adjacent frames** (frame_i with frame_i+1)
2. Uses FFmpeg PSNR algorithm to calculate similarity
3. If similarity >= threshold (default 80%), removes the later frame
4. Renumbers remaining frames sequentially (frame_0001, frame_0002, ...)

PSNR to similarity conversion:
- PSNR > 40 dB → ~95%+ similarity
- PSNR > 30 dB → ~80%+ similarity
- PSNR = infinity → Identical images

## Common Workflows

### Download and prepare a video for analysis
```bash
dotnet run scripts/prepare.cs "https://www.bilibili.com/video/BV1xx411c7mD" -o ./analysis
```

### Analyze frames in parallel
After running prepare.cs, use the Task tool to analyze images in batches. See the workflow section in SKILL.md for detailed prompts.

### Generate documentation
After frame analysis, generate `视频分析.md` with:
- Reorganized content (not timeline-based)
- Properly attributed images with frame numbers
- Sourced code blocks
- Clear structure matching video type (tutorial vs. knowledge)

## Error Handling

The script includes comprehensive error handling:
- Invalid BV ID extraction → Returns error with URL validation message
- Network failures → Retry with proper HTTP headers
- FFmpeg not found → Provides platform-specific install instructions
- API failures → Shows Bilibili API error messages

Exit codes:
- 0: Success
- 1: Error (check console output for details)
