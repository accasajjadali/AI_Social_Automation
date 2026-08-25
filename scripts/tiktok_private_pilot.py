"""Run one explicit SELF_ONLY TikTok pilot through private Cloudflare R2 media."""
from getpass import getpass
from pathlib import Path

from app.application.muapi_tiktok import MuApiTikTokClient, MuApiTikTokError, R2TemporaryVideo


def main() -> int:
    print("PRIVATE TIKTOK PILOT — nothing will be public.")
    video = Path(input("Full path to one MP4 pilot video: ").strip().strip('"'))
    endpoint = input("Cloudflare R2 S3 endpoint: ").strip()
    access_key = getpass("Cloudflare R2 Access Key ID (hidden): ").strip()
    secret_key = getpass("Cloudflare R2 Secret Access Key (hidden): ").strip()
    muapi_key = getpass("MuAPI production API key (hidden): ").strip()
    account_text = input("MuAPI TikTok account ID [1014]: ").strip() or "1014"
    title = input("Private pilot caption [AI Media Studio private pilot]: ").strip()
    title = title or "AI Media Studio private pilot"

    delivery = R2TemporaryVideo(
        endpoint_url=endpoint,
        access_key_id=access_key,
        secret_access_key=secret_key,
        bucket="social-publishing-temp",
    )
    client = MuApiTikTokClient(muapi_key)
    key = None
    confirmed = False
    try:
        print("Uploading temporary private copy to R2...")
        key, media_url = delivery.upload(video)
        print("Submitting SELF_ONLY pilot to TikTok...")
        request_id = client.publish_private(
            account_id=int(account_text), media_url=media_url, title=title
        )
        print("Waiting for MuAPI/TikTok confirmation...")
        result = client.wait(request_id)
        confirmed = True
        delivery.delete(key)
        print("SUCCESS")
        print("PRIVACY: SELF_ONLY")
        print("REQUEST ID:", result.request_id)
        print("PUBLISH ID:", result.publish_id or "confirmed")
        print("TEMPORARY R2 COPY: deleted")
        return 0
    except (MuApiTikTokError, ValueError) as error:
        print("FAILED:", str(error))
        if key and not confirmed:
            print("TEMPORARY R2 COPY: preserved because TikTok confirmation was not received")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
