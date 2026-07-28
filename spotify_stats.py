import requests
import pandas as pd
import time

# --- 설정 정보 ---
API_KEY = "4653243952f1b4447f98e5145070e207"
USERNAME = input("username: ")
RAW_CSV_PATH = "listening_history_raw.csv"
SUMMARY_CSV_PATH = "spotify_data.csv"
DEFAULT_GENRE = "Unknown Genre"  # 👈 장르 정보가 없을 때 들어갈 디폴트 문자열

BASE_URL = "https://ws.audioscrobbler.com/2.0/"


def fetch_recent_tracks(page=1, limit=200):
    """한 페이지(최대 200개)의 재생 기록을 가져옴"""
    params = {
        "method": "user.getrecenttracks",
        "user": USERNAME,
        "api_key": API_KEY,
        "format": "json",
        "limit": limit,
        "page": page,
    }
    response = requests.get(BASE_URL, params=params)
    response.raise_for_status()
    return response.json()


def fetch_artist_tags(artist, limit=3):
    """아티스트의 상위 태그(장르 관련, 아티스트 단위)를 가져옴"""
    params = {
        "method": "artist.gettoptags",
        "artist": artist,
        "api_key": API_KEY,
        "format": "json",
    }
    try:
        response = requests.get(BASE_URL, params=params)
        response.raise_for_status()
        data = response.json()

        tags = data.get("toptags", {}).get("tag", [])
        if not tags:
            return DEFAULT_GENRE  # 태그가 없으면 디폴트 문자열 반환

        tag_names = [t["name"] for t in tags[:limit]]
        result = ", ".join(tag_names)
        
        # 가져온 문자열이 비어있으면 디폴트 값, 있으면 해당 결과 반환
        return result if result.strip() else DEFAULT_GENRE

    except Exception as e:
        print(f"⚠️ 아티스트 태그 조회 실패 ({artist}): {e}")
        return DEFAULT_GENRE  # 에러 발생 시에도 디폴트 문자열 반환


def get_all_recent_tracks(max_pages=None):
    """페이지를 넘기면서 전체(또는 max_pages까지) 재생 기록을 수집"""
    all_tracks = []

    first_page = fetch_recent_tracks(page=1)
    attr = first_page["recenttracks"]["@attr"]
    total_pages = int(attr["totalPages"])

    print(f"총 {attr['total']}개의 기록, {total_pages}페이지 발견")

    pages_to_fetch = total_pages if max_pages is None else min(total_pages, max_pages)

    for page in range(1, pages_to_fetch + 1):
        print(f"페이지 {page}/{pages_to_fetch} 수집 중...")
        data = fetch_recent_tracks(page=page)
        tracks = data["recenttracks"]["track"]

        for t in tracks:
            if "date" not in t:  # 현재 재생 중(nowplaying)인 곡은 제외
                continue

            all_tracks.append({
                "artist": t["artist"]["#text"],
                "track_name": t["name"],
                "album": t.get("album", {}).get("#text", ""),
                "played_at": t["date"]["#text"],
                "played_at_uts": t["date"]["uts"],
            })

        time.sleep(0.3)

    return all_tracks


def add_artist_genre(df):
    """중복 없는 아티스트에 대해서만 장르를 조회해 붙임 (API 호출 최소화)"""
    unique_artists = df["artist"].drop_duplicates()
    genre_map = {}

    # 아티스트 단위 장르 조회
    print(f"\n🎼 {len(unique_artists)}명의 아티스트 장르를 조회합니다...")
    for i, artist in enumerate(unique_artists, 1):
        genre_map[artist] = fetch_artist_tags(artist)
        print(f"  ({i}/{len(unique_artists)}) {artist}: {genre_map[artist]}")
        time.sleep(0.3)

    # 아티스트 매핑 및 혹시 남아있을 NaN/빈값도 디폴트 문자열로 채우기
    df["genre"] = df["artist"].map(genre_map).fillna(DEFAULT_GENRE)

    return df


def save_records(tracks):
    """원본 기록과 곡별 집계 결과를 각각 CSV로 저장"""
    if not tracks:
        print("⚠️ 수집된 재생 기록이 없습니다.")
        return

    df = pd.DataFrame(tracks)

    # 아티스트 장르 붙이기
    df = add_artist_genre(df)

    # 1. 원본 개별 기록 저장
    df.to_csv(RAW_CSV_PATH, index=False, encoding="utf-8-sig")

    # 2. 아티스트+곡명+장르 기준으로 재생 횟수(count) 집계
    summary = (
        df.groupby(["artist", "track_name", "genre"])
        .agg(
            count=("track_name", "size"),
            last_played_at=("played_at", "max"),
        )
        .reset_index()
        .sort_values(by="count", ascending=False)
    )

    summary.to_csv(SUMMARY_CSV_PATH, index=False, encoding="utf-8-sig")

    print(f"\n✅ 원본 기록 {len(df)}개 → '{RAW_CSV_PATH}'에 저장")
    print(f"✅ 집계 결과 {len(summary)}곡 → '{SUMMARY_CSV_PATH}'에 저장")

    print("\n🎵 가장 많이 들은 곡 TOP 5")
    print(summary.head(5).to_string(index=False))


if __name__ == "__main__":
    # 전체 기록 제한
    tracks = get_all_recent_tracks(max_pages=None)
    save_records(tracks)