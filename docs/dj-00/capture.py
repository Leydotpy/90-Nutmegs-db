"""Reproduce DJ-00 evidence using the archived SF-06 app and its locked interpreter."""

import argparse
import ast
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid5


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="unpacked git archive of approved SF-06")
    parser.add_argument("output", type=Path, help="new directory for generated evidence")
    args = parser.parse_args()
    archive = args.archive.resolve()
    output = args.output.resolve()
    (output / "fixtures").mkdir(parents=True, exist_ok=False)
    os.chdir(archive)
    sys.path.insert(0, str(archive / "app"))
    os.environ["DJANGO_SETTINGS_MODULE"] = "conf.settings.test"

    import django

    django.setup()

    from apps.media.audio.models import Audio
    from apps.posts.podcasts.models import PlayBack
    from conf.test_api_structure import describe_routes
    from conf.test_listener_journeys import ListenerJourneyTests
    from django.apps import apps
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connection
    from django.db.migrations.loader import MigrationLoader
    from django.urls import get_resolver, resolve
    from rest_framework.test import APIClient

    if connection.vendor != "sqlite" or settings.DATABASES["default"]["NAME"] != ":memory:":
        raise RuntimeError("DJ-00 capture requires the pinned in-memory SQLite test settings")

    def write(name, obj):
        (output / name).write_text(json.dumps(obj, indent=2, sort_keys=True, default=str) + "\n")

    def review_owner(route):
        callback = route["callback"]
        family = callback.split(".")[-1]
        if family == "StaffRootView" or "Spectacular" in family:
            return "DJ-06G/DJ-23"
        if family in {
            "ExploreAPIView",
            "TrendingPodcastAPIView",
            "AutomaticPromotionAPIView",
            "HandpickedPromotionsAPIView",
            "PromotionsAPIView",
            "ImagePromotionViewSet",
        }:
            return "DJ-18"
        if family == "GiffyCallbackAPIView":
            return "DJ-18/DJ-04/DJ-24"
        if family == "RecentlyViewedPodcastAPIView":
            return "DJ-19/DJ-18"
        if "playback" in family.lower():
            return "DJ-14"
        if "audio" in route["route"] or ".audio." in callback:
            return "DJ-09/DJ-10"
        owners = {
            "memberships": "DJ-12",
            "streaming": "DJ-09/DJ-12",
            "offline": "DJ-22A/DJ-12",
            "comments": "DJ-17",
            "profile": "DJ-15",
            "queue": "DJ-15",
            "region": "DJ-08",
            "match": "DJ-08",
            "persons": "DJ-08",
            "podcasts": "DJ-07/DJ-11",
            "health": "DJ-03",
        }
        for segment in callback.split("."):
            if segment in owners:
                return owners[segment]
        raise ValueError(callback)

    routes = describe_routes(get_resolver().url_patterns)
    for route in routes:
        route["review_owner"] = review_owner(route)
    write("routes.json", routes)

    def field_details(field):
        return {
            "name": field.name,
            "kind": field.get_internal_type(),
            "null": field.null,
            "target": field.related_model._meta.label
            if field.is_relation and field.related_model
            else None,
            "unique": field.unique,
            "primary_key": field.primary_key,
        }

    models = []
    for model in apps.get_models():
        meta = model._meta
        models.append(
            {
                "label": meta.label,
                "table": meta.db_table,
                "fields": [
                    field_details(f) for f in [*meta.local_fields, *meta.local_many_to_many]
                ],
                "constraints": [c.name for c in meta.constraints],
                "unique_together": meta.unique_together,
                "indexes": [idx.name for idx in meta.indexes],
            }
        )

    tasks, receivers = [], []
    imports: list[list[str]] = []
    integrations = {
        "pycflare",
        "boto3",
        "botocore",
        "django_clerk_sdk",
        "requests",
        "httpx",
        "openai",
        "google",
        "ffmpeg",
        "faiss",
        "sklearn",
        "redis",
    }
    for source in sorted(Path("app").rglob("*.py")):
        if (
            "migrations" in source.parts
            or source.name.startswith("test")
            or "tests" in source.parts
        ):
            continue
        for node in ast.walk(ast.parse(source.read_text())):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                location = f"{source}:{node.lineno}"
                decorators = [ast.unparse(d) for d in node.decorator_list]
                if any("shared_task" in d or ".task" in d for d in decorators):
                    tasks.append([node.name, location])
                if any("receiver(" in d for d in decorators):
                    receivers.append([node.name, location, decorators])
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names = (
                    [node.module or ""]
                    if isinstance(node, ast.ImportFrom)
                    else [a.name for a in node.names]
                )
                imports.extend(
                    [name, f"{source}:{node.lineno}"]
                    for name in names
                    if name.split(".")[0] in integrations
                )

    write(
        "inventory.json",
        {
            "apps": [[a.label, a.name] for a in apps.get_app_configs()],
            "models": models,
            "migrations": sorted(MigrationLoader(connection).disk_migrations),
            "task_definitions": tasks,
            "decorated_receivers": receivers,
            "integration_import_sites": imports,
        },
    )

    call_command("migrate", interactive=False, verbosity=0)
    journey = ListenerJourneyTests()
    journey.setUp()
    client = journey.client
    assert isinstance(client, APIClient)
    listener = journey.user("sample-listener")
    other = journey.user("sample-second")
    public = journey.episode("Sample match review")
    paid = journey.episode("Sample subscriber show", premium=True, preview=True)
    cases = []

    def capture(label, method, path, body=None, project=None):
        handler = getattr(client, method.lower())
        result = handler(path, body, format="json") if body is not None else handler(path)
        payload = result.json()
        for key, alias in [
            (public.pk, "public-episode"),
            (paid.pk, "paid-episode"),
            (public.slug, "public-slug"),
            (paid.slug, "paid-slug"),
        ]:
            path = path.replace(str(key), "{" + alias + "}")
        cases.append(
            {
                "scenario": label,
                "method": method,
                "path": path,
                "request": body,
                "status": result.status_code,
                "response": project(payload) if project else payload,
                "projection": project is not None,
            }
        )

    capture("Liveness", "GET", "/health/live/")
    capture(
        "Private metadata",
        "GET",
        journey.detail_url(paid),
        project=lambda d: {
            k: d[k] for k in ["title", "visibility", "user_has_access", "downloadable"]
        },
    )
    with patch(
        "api.rest.web.apps.media.streaming.views.generate_presigned_url_for_name",
        return_value="https://media.example.invalid/test-capability",
    ):
        capture("Released content", "GET", journey.stream_url(public))
        capture("Subscriber episode preview", "GET", journey.stream_url(paid))
        capture("Private HLS", "GET", journey.stream_url(paid) + "?format=hls")

    client.force_authenticate(listener)
    checkpoint = f"/api/rest/web/apps/podcast/episode/{public.slug}/update-playback"
    resume = "/api/rest/web/apps/podcast/resume-playback/"
    capture("Owned checkpoint", "PATCH", checkpoint, {"seconds": 1200, "is_completed": False})
    capture(
        "Resume",
        "GET",
        resume,
        project=lambda d: {
            "count": d["count"],
            "positions": [i["current_timestamp"] for i in d["results"]],
        },
    )
    client.force_authenticate(other)
    capture(
        "Other listener",
        "GET",
        resume,
        project=lambda d: {"count": d["count"], "results": d["results"]},
    )
    assert [c["status"] for c in cases] == [200, 200, 200, 200, 403, 200, 200, 200]
    assert cases[-1]["response"] == {"count": 0, "results": []}
    write("fixtures/http.json", cases)

    # Give random test UUIDs reproducible values, preserving equality across all tables.
    ids = {
        str(raw): str(uuid5(NAMESPACE_URL, "urn:90nutmegs:dj00:" + name))
        for raw, name in [
            (public.podcast_id, "show"),
            (public.pk, "public"),
            (paid.pk, "paid"),
            (public.slug, "public-slug"),
            (paid.slug, "paid-slug"),
            (journey.plan.pk, "plan"),
        ]
    }

    def mapped(raw):
        return ids[str(raw)] if raw is not None else None

    write(
        "fixtures/data.json",
        {
            "source": "synthetic rows used by http.json, with normalized UUIDs",
            "users": [
                {"legacy_pk": u.pk, "legacy_subject": u.clerk_user_id} for u in [listener, other]
            ],
            "podcast": {"id": mapped(public.podcast_id)},
            "episodes": [
                {
                    "id": mapped(e.pk),
                    "slug": mapped(e.slug),
                    "podcast_id": mapped(e.podcast_id),
                    "required_plan_id": mapped(e.required_plan_id),
                    "visibility": e.visibility,
                }
                for e in [public, paid]
            ],
            "plans": [{"id": mapped(journey.plan.pk), "tier": journey.plan.tier}],
            "progress": [
                {
                    "user_id": p.user_id,
                    "episode_id": mapped(p.episode_id),
                    "current_timestamp": p.current_timestamp,
                    "is_completed": p.is_completed,
                }
                for p in PlayBack.objects.all()
            ],
            "media": [
                {
                    "episode_id": mapped(a.episode_id),
                    "quality": a.quality,
                    "master": a.master,
                    "duration": a.duration,
                }
                for episode in [public, paid]
                for a in Audio.objects.filter(episode=episode).order_by("-master", "quality")
            ],
        },
    )

    # Observe ordinary, supported client requests with the same synthetic objects.
    client.force_authenticate(None)
    anonymous_queue = client.put("/api/rest/web/apps/queue/clear/", {}, format="json").status_code
    client.force_authenticate(listener)
    client.raise_request_exception = False
    follow_path = "/api/rest/web/apps/profile/subscribe/"
    before = public.podcast.subscribers.filter(pk=listener.pk).exists()
    follow = client.post(
        follow_path,
        {"item_id": str(public.podcast_id), "app_label": "podcasts.Podcast"},
        format="json",
    )
    after = public.podcast.subscribers.filter(pk=listener.pk).exists()
    library = client.get("/api/rest/web/apps/profile/subscriptions/podcast/")
    partial = client.patch(checkpoint, {"seconds": 721}, format="json")
    audio_id = public.audios.first().pk
    audio_path = f"/api/rest/dashboard/apps/podcasts/episodes/{public.pk}/audio/{audio_id}/"
    actions = vars(resolve(audio_path).func)["actions"]
    write(
        "observations.json",
        {
            "follow": {
                "status": follow.status_code,
                "follow_before": before,
                "follow_after": after,
            },
            "followed_show_list": library.status_code,
            "partial_checkpoint": partial.status_code,
            "anonymous_queue_clear": anonymous_queue,
            "resolved_audio_actions": actions,
        },
    )
    print(f"Captured {len(routes)} routes, {len(models)} models and {len(cases)} HTTP examples.")


if __name__ == "__main__":
    main()
