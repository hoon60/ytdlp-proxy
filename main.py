"""
yt-dlp Download Proxy API
YouTube 영상 다운로드 전용 프록시 서버.
SwingAI 메인 서버와 분리하여 IP 차단 우회.
"""
import os
import shutil
import subprocess
import tempfile
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

app = FastAPI(title="yt-dlp Proxy", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class DownloadRequest(BaseModel):
    url: str
    max_duration: int = 60
    max_height: int = 720


@app.get("/health")
async def health():
    """서버 상태 확인"""
    try:
        r = subprocess.run(["yt-dlp", "--version"], capture_output=True, timeout=5, encoding="utf-8")
        version = r.stdout.strip()
    except Exception:
        version = "unknown"
    return {"status": "healthy", "ytdlp_version": version}


@app.post("/download")
async def download_video(req: DownloadRequest):
    """YouTube 영상 다운로드 후 파일 반환"""
    url = req.url.strip()
    if not any(d in url for d in ["youtube.com", "youtu.be"]):
        raise HTTPException(400, "YouTube URL만 지원합니다")

    workdir = tempfile.mkdtemp(prefix="ytproxy_")

    # Node.js runtime 확인
    js_opts = []
    if shutil.which("node"):
        js_opts = ["--js-runtimes", "node"]

    cmd = [
        "yt-dlp",
        "--match-filter", f"duration < {req.max_duration}",
        "-f", f"bestvideo[vcodec^=avc1][height<={req.max_height}]+bestaudio[ext=m4a]/best[ext=mp4][height<={req.max_height}]/best",
        "--merge-output-format", "mp4",
        "--recode-video", "mp4",
        "--remote-components", "ejs:github",
        "--no-playlist",
        "--no-check-certificates",
        "--extractor-retries", "3",
        "-o", os.path.join(workdir, "video.%(ext)s"),
    ] + js_opts + [url]

    try:
        result = subprocess.run(
            cmd, capture_output=True, timeout=120,
            encoding="utf-8", errors="replace",
        )

        if result.returncode != 0:
            stderr = result.stderr[:300]
            # 다른 클라이언트로 재시도
            for client in ["android_vr", "mweb", "ios"]:
                cmd2 = [
                    "yt-dlp",
                    "--match-filter", f"duration < {req.max_duration}",
                    "-f", f"best[height<={req.max_height}]/best",
                    "--recode-video", "mp4",
                    "--extractor-args", f"youtube:player_client={client}",
                    "--no-playlist", "--no-check-certificates",
                    "-o", os.path.join(workdir, "video.%(ext)s"),
                ] + js_opts + [url]
                r2 = subprocess.run(cmd2, capture_output=True, timeout=120, encoding="utf-8", errors="replace")
                if r2.returncode == 0:
                    break
            else:
                shutil.rmtree(workdir, ignore_errors=True)
                raise HTTPException(502, f"YouTube 다운로드 실패: {stderr[:200]}")

        # 다운로드된 파일 찾기
        for f in os.listdir(workdir):
            if f.endswith((".mp4", ".webm", ".mkv")):
                filepath = os.path.join(workdir, f)
                return FileResponse(
                    filepath,
                    media_type="video/mp4",
                    filename="video.mp4",
                    background=None,  # cleanup은 별도
                )

        shutil.rmtree(workdir, ignore_errors=True)
        raise HTTPException(502, "다운로드된 파일을 찾을 수 없습니다")

    except subprocess.TimeoutExpired:
        shutil.rmtree(workdir, ignore_errors=True)
        raise HTTPException(504, "다운로드 시간 초과 (120초)")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8001)))
