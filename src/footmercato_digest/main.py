"""Point d'entrée CLI.

python -m footmercato_digest              # exécution normale (cron)
python -m footmercato_digest --dry-run    # affiche les résumés sans envoyer ni sauvegarder
python -m footmercato_digest --video-id X # force le résumé d'une vidéo précise
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import UTC, datetime, timedelta

import httpx

from footmercato_digest.config import Settings
from footmercato_digest.feed import FeedUnavailableError, fetch_feed
from footmercato_digest.models import Video
from footmercato_digest.notifier import ConsoleNotifier, Notifier, TelegramNotifier
from footmercato_digest.pipeline import process_video, run
from footmercato_digest.state import State, load_state, save_state
from footmercato_digest.summarizer import GeminiSummarizer

log = logging.getLogger("footmercato_digest")


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="footmercato-digest",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--dry-run", action="store_true", help="n'envoie rien, ne sauvegarde rien")
    parser.add_argument("--video-id", help="résume uniquement cette vidéo (ignore l'état)")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    # httpx logue les URLs, et l'URL Telegram contient le token du bot.
    for noisy in ("httpx", "httpx2", "httpcore", "google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def _build_notifier(settings: Settings, dry_run: bool, http: httpx.Client) -> Notifier:
    if dry_run:
        return ConsoleNotifier()
    if settings.telegram_bot_token is None or not settings.telegram_chat_id:
        raise SystemExit("TELEGRAM_BOT_TOKEN et TELEGRAM_CHAT_ID sont requis (ou --dry-run).")
    return TelegramNotifier(
        settings.telegram_bot_token.get_secret_value(), settings.telegram_chat_id, http
    )


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    _setup_logging(args.verbose)
    settings = Settings()  # type: ignore[call-arg]  # valeurs fournies par l'environnement

    summarizer = GeminiSummarizer(
        api_key=settings.gemini_api_key.get_secret_value(),
        models=[settings.gemini_model, settings.gemini_fallback_model],
    )
    now = datetime.now(UTC)

    with httpx.Client(timeout=settings.http_timeout_seconds, follow_redirects=True) as http:
        notifier = _build_notifier(settings, args.dry_run, http)
        try:
            videos = fetch_feed(http, settings.feed_url)
        except FeedUnavailableError as exc:
            if not args.video_id:
                # Panne passagère côté YouTube : rien n'est perdu, le prochain run rattrape.
                log.warning("%s ; exécution ignorée, nouvel essai au prochain run", exc)
                return 0
            log.warning("%s ; résumé forcé sans les métadonnées du flux", exc)
            videos = []

        if args.video_id:
            video = next(
                (v for v in videos if v.video_id == args.video_id),
                Video(
                    video_id=args.video_id,
                    title=f"Vidéo {args.video_id}",
                    url=f"https://www.youtube.com/watch?v={args.video_id}",
                    published=now,
                ),
            )
            process_video(video, summarizer=summarizer, notifier=notifier)
            return 0

        state = load_state(settings.state_file)

        def checkpoint(current: State) -> None:
            if not args.dry_run:
                save_state(settings.state_file, current)

        report = run(
            videos,
            state,
            summarizer=summarizer,
            notifier=notifier,
            now=now,
            max_age=timedelta(hours=settings.max_video_age_hours),
            max_videos=settings.max_videos_per_run,
            max_attempts=settings.max_attempts,
            checkpoint=checkpoint,
        )
        checkpoint(state)

    log.info(
        "Terminé : %d envoyée(s), %d à réessayer, %d abandonnée(s), %d ignorée(s) (historique)",
        len(report.sent),
        len(report.retry_later),
        len(report.gave_up),
        len(report.bootstrapped),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
