"""
YouTube Researcher - キーワード検索 + 字幕取得 + スプレッドシート出力
"""

import argparse
import os
import sys
from datetime import datetime
from typing import Optional

from dotenv import load_dotenv
from googleapiclient.discovery import build
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
)
import gspread
from google.oauth2.service_account import Credentials

# .env読み込み（ローカル優先）
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(dotenv_path=os.path.join(SCRIPT_DIR, ".env"))

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
GOOGLE_SHEETS_CREDENTIALS_PATH = os.getenv("GOOGLE_SHEETS_CREDENTIALS_PATH")

# スプレッドシートのスコープ
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def search_videos(
    youtube,
    keyword: str,
    max_results: int = 100,
    order: str = "relevance",
    published_after: Optional[str] = None,
) -> list[str]:
    """キーワードで動画を検索し、video_idリストを返す"""
    video_ids = []
    next_page_token = None

    while len(video_ids) < max_results:
        # 1回のリクエストで最大50件
        results_to_fetch = min(50, max_results - len(video_ids))

        search_params = {
            "part": "id",
            "q": keyword,
            "type": "video",
            "maxResults": results_to_fetch,
            "order": order,
        }

        if published_after:
            search_params["publishedAfter"] = published_after

        if next_page_token:
            search_params["pageToken"] = next_page_token

        response = youtube.search().list(**search_params).execute()

        for item in response.get("items", []):
            video_ids.append(item["id"]["videoId"])

        next_page_token = response.get("nextPageToken")
        if not next_page_token:
            break

        print(f"[INFO] {len(video_ids)} videos found...")

    return video_ids[:max_results]


def get_channel_subscribers(youtube, channel_ids: list[str]) -> dict[str, str]:
    """チャンネル登録者数を取得"""
    subscribers = {}

    # 50件ずつバッチ処理
    unique_ids = list(set(channel_ids))
    for i in range(0, len(unique_ids), 50):
        batch_ids = unique_ids[i:i + 50]

        response = youtube.channels().list(
            part="statistics",
            id=",".join(batch_ids),
        ).execute()

        for item in response.get("items", []):
            channel_id = item["id"]
            stats = item.get("statistics", {})
            subscribers[channel_id] = stats.get("subscriberCount", "0")

    return subscribers


def calculate_engagement_rate(view_count: str, like_count: str, comment_count: str) -> str:
    """エンゲージメント率を計算 (高評価+コメント)/再生回数*100"""
    try:
        views = int(view_count) if view_count else 0
        likes = int(like_count) if like_count else 0
        comments = int(comment_count) if comment_count else 0

        if views == 0:
            return "0.00%"

        rate = (likes + comments) / views * 100
        return f"{rate:.2f}%"
    except (ValueError, ZeroDivisionError):
        return "0.00%"


def get_video_details(youtube, video_ids: list[str]) -> list[dict]:
    """動画の詳細情報を取得"""
    videos = []

    # 50件ずつバッチ処理
    for i in range(0, len(video_ids), 50):
        batch_ids = video_ids[i:i + 50]

        response = youtube.videos().list(
            part="snippet,statistics,contentDetails",
            id=",".join(batch_ids),
        ).execute()

        for item in response.get("items", []):
            snippet = item.get("snippet", {})
            statistics = item.get("statistics", {})
            content_details = item.get("contentDetails", {})

            view_count = statistics.get("viewCount", "0")
            like_count = statistics.get("likeCount", "0")
            comment_count = statistics.get("commentCount", "0")

            videos.append({
                "video_id": item["id"],
                "title": snippet.get("title", ""),
                "description": snippet.get("description", ""),
                "channel_name": snippet.get("channelTitle", ""),
                "channel_id": snippet.get("channelId", ""),
                "published_at": snippet.get("publishedAt", ""),
                "view_count": view_count,
                "like_count": like_count,
                "comment_count": comment_count,
                "engagement_rate": calculate_engagement_rate(view_count, like_count, comment_count),
                "duration": content_details.get("duration", ""),
                "tags": ", ".join(snippet.get("tags", [])),
                "category_id": snippet.get("categoryId", ""),
                "thumbnail_url": snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
            })

        print(f"[INFO] {len(videos)} video details fetched...")

    # チャンネル登録者数を取得
    channel_ids = [v["channel_id"] for v in videos]
    subscribers = get_channel_subscribers(youtube, channel_ids)

    # 登録者数を各動画に追加
    for video in videos:
        video["subscriber_count"] = subscribers.get(video["channel_id"], "0")

    print(f"[INFO] Channel subscriber counts fetched")

    return videos


def filter_by_keyword(videos: list[dict], keyword: str) -> list[dict]:
    """タイトルにキーワードを含む動画のみフィルタ"""
    keyword_lower = keyword.lower()
    filtered = [v for v in videos if keyword_lower in v["title"].lower()]
    print(f"[INFO] Filtered: {len(filtered)}/{len(videos)} videos match keyword in title")
    return filtered


def get_transcript_ytdlp(video_id: str) -> str:
    """yt-dlpで字幕を取得（フォールバック用）"""
    import subprocess
    import tempfile
    import glob

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            # 字幕をダウンロード（日本語優先、なければ英語、なければ自動生成）
            cmd = [
                "yt-dlp",
                "--skip-download",
                "--write-subs",
                "--write-auto-subs",
                "--sub-langs", "ja,en",
                "--sub-format", "vtt",
                "-o", f"{tmpdir}/%(id)s.%(ext)s",
                f"https://www.youtube.com/watch?v={video_id}"
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=60
            )

            # ダウンロードされた字幕ファイルを探す
            vtt_files = glob.glob(f"{tmpdir}/*.vtt")
            if not vtt_files:
                return ""

            # 字幕ファイルを読み込んでテキスト抽出
            with open(vtt_files[0], "r", encoding="utf-8") as f:
                content = f.read()

            # VTT形式からテキストのみ抽出
            lines = []
            for line in content.split("\n"):
                line = line.strip()
                # タイムスタンプ行やヘッダーをスキップ
                if not line:
                    continue
                if line.startswith("WEBVTT"):
                    continue
                if "-->" in line:
                    continue
                if line.startswith("Kind:") or line.startswith("Language:"):
                    continue
                # HTMLタグを除去
                import re
                line = re.sub(r"<[^>]+>", "", line)
                if line:
                    lines.append(line)

            # 重複を除去（連続する同じ行）
            unique_lines = []
            prev = ""
            for line in lines:
                if line != prev:
                    unique_lines.append(line)
                    prev = line

            return " ".join(unique_lines)

    except Exception as e:
        print(f"[WARN] yt-dlp transcript error for {video_id}: {e}")
        return ""


def get_transcript(video_id: str) -> str:
    """動画の字幕を取得（youtube-transcript-api → yt-dlp フォールバック）"""
    # まずyoutube-transcript-apiを試す
    try:
        ytt_api = YouTubeTranscriptApi()
        transcript_list = ytt_api.fetch(video_id, languages=["ja", "en"])

        # テキストを結合
        full_text = " ".join([entry.text for entry in transcript_list])
        return full_text

    except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable):
        # 字幕がない場合はyt-dlpも試さない
        return ""
    except Exception as e:
        # IPブロック等の場合はyt-dlpでフォールバック
        print(f"[INFO] Trying yt-dlp fallback for {video_id}...")
        return get_transcript_ytdlp(video_id)


def add_transcripts(videos: list[dict]) -> list[dict]:
    """全動画に字幕を追加"""
    for i, video in enumerate(videos):
        video["transcript"] = get_transcript(video["video_id"])
        print(f"[INFO] Transcript {i + 1}/{len(videos)}: {video['video_id']}")
    return videos


def split_text(text: str, max_length: int = 49000) -> list[str]:
    """長いテキストを指定文字数で分割"""
    if not text:
        return [""]
    chunks = []
    for i in range(0, len(text), max_length):
        chunks.append(text[i:i + max_length])
    return chunks


def output_to_sheets(
    videos: list[dict],
    sheet_id: str,
    sheet_name: str = "YouTube Research",
) -> str:
    """Google Sheetsに出力"""
    if not GOOGLE_SHEETS_CREDENTIALS_PATH:
        raise ValueError("GOOGLE_SHEETS_CREDENTIALS_PATH not set in .env")

    creds = Credentials.from_service_account_file(
        GOOGLE_SHEETS_CREDENTIALS_PATH,
        scopes=SCOPES,
    )
    client = gspread.authorize(creds)

    spreadsheet = client.open_by_key(sheet_id)

    # 文字起こしの最大分割数を計算
    max_transcript_chunks = 1
    for video in videos:
        transcript = video.get("transcript", "")
        chunks = split_text(transcript)
        max_transcript_chunks = max(max_transcript_chunks, len(chunks))

    # シートを取得または作成（十分な列数を確保）
    cols_needed = 14 + max_transcript_chunks
    try:
        worksheet = spreadsheet.worksheet(sheet_name)
        worksheet.clear()
        # 列数が足りなければ拡張
        if worksheet.col_count < cols_needed:
            worksheet.resize(cols=cols_needed)
    except gspread.WorksheetNotFound:
        worksheet = spreadsheet.add_worksheet(title=sheet_name, rows=1000, cols=cols_needed)

    # ヘッダー（日本語表記）- 文字起こしは分割数に応じて複数列
    headers = [
        "投稿日時",
        "サムネイル",
        "タイトル",
        "チャンネル名",
        "登録者数",
        "再生回数",
        "高評価数",
        "コメント数",
        "エンゲージメント率",
    ]
    # 文字起こし列を追加
    for i in range(max_transcript_chunks):
        if max_transcript_chunks == 1:
            headers.append("文字起こし")
        else:
            headers.append(f"文字起こし{i + 1}")

    headers.extend([
        "動画時間",
        "タグ",
        "説明文",
        "動画URL",
        "動画ID",
        "チャンネルID",
        "カテゴリID",
    ])

    # データ準備
    rows = [headers]
    for video in videos:
        thumbnail_url = video.get("thumbnail_url", "")
        # IMAGE関数でサムネイル表示
        thumbnail_formula = f'=IMAGE("{thumbnail_url}")' if thumbnail_url else ""

        # 文字起こしを分割
        transcript_chunks = split_text(video.get("transcript", ""))
        # 足りない分は空文字で埋める
        while len(transcript_chunks) < max_transcript_chunks:
            transcript_chunks.append("")

        row = [
            video.get("published_at", ""),
            thumbnail_formula,
            video.get("title", ""),
            video.get("channel_name", ""),
            video.get("subscriber_count", ""),
            video.get("view_count", ""),
            video.get("like_count", ""),
            video.get("comment_count", ""),
            video.get("engagement_rate", ""),
        ]
        # 文字起こし列を追加
        row.extend(transcript_chunks)

        row.extend([
            video.get("duration", ""),
            video.get("tags", ""),
            video.get("description", ""),
            f"https://www.youtube.com/watch?v={video.get('video_id', '')}",
            video.get("video_id", ""),
            video.get("channel_id", ""),
            video.get("category_id", ""),
        ])
        rows.append(row)

    # バッチ更新（USER_ENTEREDで数式を有効化）
    worksheet.update(rows, "A1", value_input_option="USER_ENTERED")

    sheet_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}"
    print(f"[OK] Output to: {sheet_url}")
    return sheet_url


def main():
    parser = argparse.ArgumentParser(description="YouTube Researcher")
    parser.add_argument("--keyword", required=True, help="Search keyword")
    parser.add_argument("--max-results", type=int, default=100, help="Max results (default: 100)")
    parser.add_argument("--sheet-id", required=True, help="Google Spreadsheet ID")
    parser.add_argument("--sheet-name", default="YouTube Research", help="Sheet name")
    parser.add_argument("--published-after", help="Filter by date (ISO format: 2025-01-01T00:00:00Z)")
    parser.add_argument("--order", default="relevance", choices=["relevance", "date", "viewCount"], help="Sort order")
    parser.add_argument("--filter-title", action="store_true", help="Filter by keyword in title")

    args = parser.parse_args()

    if not YOUTUBE_API_KEY:
        print("[ERROR] YOUTUBE_API_KEY not set in .env")
        sys.exit(1)

    print(f"[INFO] Searching for: {args.keyword}")

    # YouTube API初期化
    youtube = build("youtube", "v3", developerKey=YOUTUBE_API_KEY)

    # 1. 検索
    video_ids = search_videos(
        youtube,
        keyword=args.keyword,
        max_results=args.max_results,
        order=args.order,
        published_after=args.published_after,
    )
    print(f"[OK] Found {len(video_ids)} videos")

    # 2. 詳細取得
    videos = get_video_details(youtube, video_ids)

    # 3. タイトルフィルタ（オプション）
    if args.filter_title:
        videos = filter_by_keyword(videos, args.keyword)

    # 4. 字幕取得
    videos = add_transcripts(videos)

    # 5. スプレッドシート出力
    sheet_url = output_to_sheets(
        videos,
        sheet_id=args.sheet_id,
        sheet_name=args.sheet_name,
    )

    print(f"[OK] Complete! {len(videos)} videos exported")
    print(f"[OK] Sheet URL: {sheet_url}")


if __name__ == "__main__":
    main()
