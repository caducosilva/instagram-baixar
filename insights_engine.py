"""Motor analitico e extracao de insights do Instagram.

Processa seguidores, seguidos, curtidores, comentarios e calcula
metricas de reciprocidade e engajamento para perfis.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Any

import requests

from session import COOKIES_FILE
from instagram_api import (
    _session_from_cookies,
    _json_or_raise,
    fetch_profile,
    list_posts,
    MediaItem,
)


@dataclass
class UserSummary:
    pk: str
    username: str
    full_name: str
    is_private: bool = False
    is_verified: bool = False
    profile_pic_url: str = ""
    followed_by_viewer: bool = False
    follows_viewer: bool = False


@dataclass
class PostMetric:
    media_id: str
    shortcode: str
    url: str
    typename: str
    caption: str
    taken_at: int
    date_str: str
    likes_count: int
    comments_count: int
    likers: list[str] = field(default_factory=list)
    commenters: list[str] = field(default_factory=list)


@dataclass
class UserEngagement:
    username: str
    full_name: str
    likes_count: int = 0
    posts_liked_count: int = 0
    pct_posts_liked: float = 0.0
    comments_count: int = 0
    posts_commented_count: int = 0
    pct_posts_commented: float = 0.0
    engagement_score: float = 0.0
    relationship: str = "Nao conectado"
    is_follower: bool = False
    is_following: bool = False
    is_mutual: bool = False


@dataclass
class InsightReport:
    target_username: str
    target_user_id: str
    target_full_name: str
    is_private: bool
    analyzed_at: float
    total_followers_count: int
    total_following_count: int
    total_posts_analyzed: int
    followers: list[dict]
    following: list[dict]
    mutual_followers: list[dict]
    unreciprocated_following: list[dict]
    fans_unfollowed: list[dict]
    recent_following: list[dict]
    posts_metrics: list[PostMetric]
    top_likers: list[UserEngagement]
    top_commenters: list[UserEngagement]
    super_engagers: list[UserEngagement]
    summary_kpis: dict[str, Any]
    common_with_viewer: list[dict] = field(default_factory=list)


GRAPHQL_FOLLOWERS_HASH = "37479f2b8209594dde7facb0d904896a"
GRAPHQL_FOLLOWING_HASH = "58712303d941c6855d4e888c5f0cd22f"


def fetch_mutual_followers_with_viewer(
    target_user_id: str,
    cookies_path: Path = COOKIES_FILE,
) -> list[dict]:
    """Busca os seguidores em comum entre a conta autenticada e o perfil alvo."""
    s = _session_from_cookies(cookies_path)
    url = f"https://www.instagram.com/api/v1/friendships/{target_user_id}/mutual_followers/"
    try:
        r = s.get(url, timeout=20)
        if r.status_code == 200:
            payload = r.json()
            users = payload.get("users") or []
            return [
                {
                    "pk": str(u.get("pk") or u.get("id") or ""),
                    "username": (u.get("username") or "").strip().lower(),
                    "full_name": u.get("full_name") or "",
                    "is_private": bool(u.get("is_private")),
                    "is_verified": bool(u.get("is_verified")),
                }
                for u in users
                if u.get("username")
            ]
    except Exception:
        pass
    return []


def _fetch_followers_graphql(
    s: requests.Session,
    user_id: str,
    limit: int = 10_000,
    on_progress: Callable[[str, int, int], None] | None = None,
) -> list[dict]:
    """Fallback via GraphQL query_hash para contas de terceiros."""
    followers: list[dict] = []
    end_cursor = None
    page = 0

    while len(followers) < limit:
        page += 1
        variables: dict[str, Any] = {
            "id": user_id,
            "include_reel": True,
            "fetch_mutual": True,
            "first": min(50, limit - len(followers)),
        }
        if end_cursor:
            variables["after"] = end_cursor

        try:
            r = s.get(
                "https://www.instagram.com/graphql/query/",
                params={
                    "query_hash": GRAPHQL_FOLLOWERS_HASH,
                    "variables": json.dumps(variables),
                },
                timeout=30,
            )
            if r.status_code != 200:
                break
            payload = r.json()
            edge_data = (
                payload.get("data", {})
                .get("user", {})
                .get("edge_followed_by", {})
            )
            edges = edge_data.get("edges") or []
            if not edges:
                break

            for e in edges:
                node = e.get("node") or {}
                uname = (node.get("username") or "").strip().lower()
                if not uname:
                    continue
                followers.append(
                    {
                        "pk": str(node.get("id") or ""),
                        "username": uname,
                        "full_name": node.get("full_name") or "",
                        "is_private": bool(node.get("is_private")),
                        "is_verified": bool(node.get("is_verified")),
                        "profile_pic_url": node.get("profile_pic_url") or "",
                    }
                )
                if len(followers) >= limit:
                    break

            if on_progress:
                on_progress(
                    f"Seguidores (GraphQL): pagina {page}, {len(followers)} mapeados...",
                    len(followers),
                    limit,
                )

            page_info = edge_data.get("page_info") or {}
            if not page_info.get("has_next_page"):
                break
            end_cursor = page_info.get("end_cursor")
            if not end_cursor:
                break
            time.sleep(0.4)
        except Exception:
            break

    return followers


def _fetch_following_graphql(
    s: requests.Session,
    user_id: str,
    limit: int = 10_000,
    on_progress: Callable[[str, int, int], None] | None = None,
) -> list[dict]:
    """Fallback via GraphQL query_hash para perfis seguidos de contas de terceiros."""
    following: list[dict] = []
    end_cursor = None
    page = 0

    while len(following) < limit:
        page += 1
        variables: dict[str, Any] = {
            "id": user_id,
            "include_reel": True,
            "fetch_mutual": True,
            "first": min(50, limit - len(following)),
        }
        if end_cursor:
            variables["after"] = end_cursor

        try:
            r = s.get(
                "https://www.instagram.com/graphql/query/",
                params={
                    "query_hash": GRAPHQL_FOLLOWING_HASH,
                    "variables": json.dumps(variables),
                },
                timeout=30,
            )
            if r.status_code != 200:
                break
            payload = r.json()
            edge_data = (
                payload.get("data", {})
                .get("user", {})
                .get("edge_follow", {})
            )
            edges = edge_data.get("edges") or []
            if not edges:
                break

            for e in edges:
                node = e.get("node") or {}
                uname = (node.get("username") or "").strip().lower()
                if not uname:
                    continue
                following.append(
                    {
                        "order_index": len(following) + 1,
                        "pk": str(node.get("id") or ""),
                        "username": uname,
                        "full_name": node.get("full_name") or "",
                        "is_private": bool(node.get("is_private")),
                        "is_verified": bool(node.get("is_verified")),
                        "profile_pic_url": node.get("profile_pic_url") or "",
                    }
                )
                if len(following) >= limit:
                    break

            if on_progress:
                on_progress(
                    f"Seguidos (GraphQL): pagina {page}, {len(following)} mapeados...",
                    len(following),
                    limit,
                )

            page_info = edge_data.get("page_info") or {}
            if not page_info.get("has_next_page"):
                break
            end_cursor = page_info.get("end_cursor")
            if not end_cursor:
                break
            time.sleep(0.4)
        except Exception:
            break

    return following


def fetch_profile_followers(
    user_id: str,
    limit: int | None = None,
    cookies_path: Path = COOKIES_FILE,
    on_progress: Callable[[str, int, int], None] | None = None,
) -> list[dict]:
    """Busca lista de seguidores de um perfil com paginacao e fallback GraphQL para terceiros."""
    s = _session_from_cookies(cookies_path)
    followers: list[dict] = []
    max_id = None
    page = 0
    hard_cap = limit if limit is not None else 10_000

    if on_progress:
        on_progress("Iniciando busca de seguidores...", 0, 0)

    # 1. Tenta API v1 REST
    while len(followers) < hard_cap:
        page += 1
        params: dict[str, Any] = {
            "count": min(50, hard_cap - len(followers)),
            "search_surface": "follow_list_page",
        }
        if max_id:
            params["max_id"] = max_id

        url = f"https://www.instagram.com/api/v1/friendships/{user_id}/followers/"
        try:
            r = s.get(url, params=params, timeout=30)
        except Exception as e:
            if on_progress:
                on_progress(f"Aviso na conexao de seguidores: {e}", len(followers), 0)
            break

        if r.status_code in (401, 403):
            raise RuntimeError("Sessao expirada ao buscar seguidores. Conecte o Chrome de novo.")
        if r.status_code != 200:
            break

        payload = r.json() if r.text and r.text[:1] in "{[" else {}
        users = payload.get("users") or []
        if not users:
            break

        for u in users:
            pk = str(u.get("pk") or u.get("id") or "")
            uname = (u.get("username") or "").strip().lower()
            if not uname:
                continue
            followers.append(
                {
                    "pk": pk,
                    "username": uname,
                    "full_name": u.get("full_name") or "",
                    "is_private": bool(u.get("is_private")),
                    "is_verified": bool(u.get("is_verified")),
                    "profile_pic_url": u.get("profile_pic_url") or "",
                }
            )
            if len(followers) >= hard_cap:
                break

        if on_progress:
            on_progress(
                f"Seguidores: pagina {page}, {len(followers)} mapeados...",
                len(followers),
                hard_cap if limit else 0,
            )

        max_id = payload.get("next_max_id")
        if not max_id:
            break
        time.sleep(0.4)

    # 2. Se a API REST v1 veio vazia (comum para perfis de terceiros), usa GraphQL
    if not followers:
        if on_progress:
            on_progress("Buscando seguidores via endpoint estendido...", 0, hard_cap)
        followers = _fetch_followers_graphql(
            s, user_id, limit=hard_cap, on_progress=on_progress
        )

    if on_progress:
        on_progress(
            f"Seguidores: total de {len(followers)} mapeados",
            len(followers),
            len(followers),
        )
    return followers


def fetch_profile_following(
    user_id: str,
    limit: int | None = None,
    cookies_path: Path = COOKIES_FILE,
    on_progress: Callable[[str, int, int], None] | None = None,
) -> list[dict]:
    """Busca lista de perfis seguidos por uma conta com fallback GraphQL para terceiros."""
    s = _session_from_cookies(cookies_path)
    following: list[dict] = []
    max_id = None
    page = 0
    hard_cap = limit if limit is not None else 10_000

    if on_progress:
        on_progress("Iniciando busca de seguidos...", 0, 0)

    # 1. Tenta API v1 REST
    while len(following) < hard_cap:
        page += 1
        params: dict[str, Any] = {
            "count": min(50, hard_cap - len(following)),
        }
        if max_id:
            params["max_id"] = max_id

        url = f"https://www.instagram.com/api/v1/friendships/{user_id}/following/"
        try:
            r = s.get(url, params=params, timeout=30)
        except Exception as e:
            if on_progress:
                on_progress(f"Aviso na conexao de seguidos: {e}", len(following), 0)
            break

        if r.status_code in (401, 403):
            raise RuntimeError("Sessao expirada ao buscar seguidos. Conecte o Chrome de novo.")
        if r.status_code != 200:
            break

        payload = r.json() if r.text and r.text[:1] in "{[" else {}
        users = payload.get("users") or []
        if not users:
            break

        for idx, u in enumerate(users, start=len(following) + 1):
            pk = str(u.get("pk") or u.get("id") or "")
            uname = (u.get("username") or "").strip().lower()
            if not uname:
                continue
            following.append(
                {
                    "order_index": idx,
                    "pk": pk,
                    "username": uname,
                    "full_name": u.get("full_name") or "",
                    "is_private": bool(u.get("is_private")),
                    "is_verified": bool(u.get("is_verified")),
                    "profile_pic_url": u.get("profile_pic_url") or "",
                }
            )
            if len(following) >= hard_cap:
                break

        if on_progress:
            on_progress(
                f"Seguidos: pagina {page}, {len(following)} mapeados...",
                len(following),
                hard_cap if limit else 0,
            )

        max_id = payload.get("next_max_id")
        if not max_id:
            break
        time.sleep(0.4)

    # 2. Se a API REST v1 veio vazia (comum para terceiros), usa GraphQL
    if not following:
        if on_progress:
            on_progress("Buscando seguidos recentes via endpoint estendido...", 0, hard_cap)
        following = _fetch_following_graphql(
            s, user_id, limit=hard_cap, on_progress=on_progress
        )

    if on_progress:
        on_progress(
            f"Seguidos: total de {len(following)} mapeados",
            len(following),
            len(following),
        )
    return following


def fetch_post_likers(
    media_id: str,
    cookies_path: Path = COOKIES_FILE,
) -> list[dict]:
    """Obtem lista de usuarios que curtiram uma postagem especifica."""
    s = _session_from_cookies(cookies_path)
    clean_id = str(media_id).split("_")[0]
    url = f"https://www.instagram.com/api/v1/media/{clean_id}/likers/"
    try:
        r = s.get(url, timeout=20)
        if r.status_code == 200:
            payload = r.json()
            users = payload.get("users") or []
            return [
                {
                    "pk": str(u.get("pk") or u.get("id") or ""),
                    "username": (u.get("username") or "").strip().lower(),
                    "full_name": u.get("full_name") or "",
                }
                for u in users
                if u.get("username")
            ]
    except Exception:
        pass
    return []


def fetch_post_comments(
    media_id: str,
    limit: int = 150,
    cookies_path: Path = COOKIES_FILE,
) -> list[dict]:
    """Obtem lista de comentarios e autores de uma postagem."""
    s = _session_from_cookies(cookies_path)
    clean_id = str(media_id).split("_")[0]
    comments: list[dict] = []
    min_id = None

    for _ in range(5):
        url = f"https://www.instagram.com/api/v1/media/{clean_id}/comments/"
        params: dict[str, Any] = {
            "can_support_threading": "true",
            "permalink_enabled": "false",
        }
        if min_id:
            params["min_id"] = min_id

        try:
            r = s.get(url, params=params, timeout=20)
            if r.status_code != 200:
                break
            payload = r.json()
            raw_comments = payload.get("comments") or []
            if not raw_comments:
                break

            for c in raw_comments:
                u = c.get("user") or {}
                uname = (u.get("username") or "").strip().lower()
                if not uname:
                    continue
                comments.append(
                    {
                        "pk": str(u.get("pk") or u.get("id") or ""),
                        "username": uname,
                        "full_name": u.get("full_name") or "",
                        "text": c.get("text") or "",
                        "created_at": int(c.get("created_at") or 0),
                        "comment_like_count": int(c.get("comment_like_count") or 0),
                    }
                )
                if len(comments) >= limit:
                    break

            if len(comments) >= limit or not payload.get("has_more_comments"):
                break
            min_id = payload.get("next_min_id")
            if not min_id:
                break
            time.sleep(0.3)
        except Exception:
            break

    return comments


def _resolve_numeric_media_id(item: MediaItem, s: requests.Session | None = None) -> str:
    """Extrai id numerico de uma midia via conversao matematica instantanea de shortcode."""
    token = item.shortcode.split("_")[0]
    if token.isdigit() and len(token) >= 10:
        return token
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    try:
        media_id = 0
        for char in token:
            media_id = (media_id * 64) + alphabet.index(char)
        if media_id > 0:
            return str(media_id)
    except Exception:
        pass
    return token


def analyze_profile_insights(
    username: str,
    posts_limit: int = 50,
    max_followers: int | None = None,
    max_following: int | None = None,
    cookies_path: Path = COOKIES_FILE,
    on_progress: Callable[[str, int, int], None] | None = None,
) -> InsightReport:
    """Executa a analise completa de perfil: seguidores, seguidos, engajamento e ranking."""
    clean_user = username.lower().strip().lstrip("@")
    if on_progress:
        on_progress(f"Carregando informacoes do perfil @{clean_user}...", 0, 100)

    profile_data = fetch_profile(clean_user, cookies_path)
    user_id = str(profile_data.get("id") or "")
    if not user_id:
        raise RuntimeError(f"Nao foi possivel obter o ID do perfil @{clean_user}")

    full_name = profile_data.get("full_name") or clean_user
    is_priv = bool(profile_data.get("is_private"))
    s = _session_from_cookies(cookies_path)

    # 1. Busca lista de seguidos (following)
    if on_progress:
        on_progress("Mapeando lista de contas seguidas...", 10, 100)
    following_list = fetch_profile_following(
        user_id, limit=max_following, cookies_path=cookies_path, on_progress=on_progress
    )

    # 2. Busca lista de seguidores (followers)
    if on_progress:
        on_progress("Mapeando lista de seguidores...", 25, 100)
    followers_list = fetch_profile_followers(
        user_id, limit=max_followers, cookies_path=cookies_path, on_progress=on_progress
    )

    # 3. Mapeamentos de conjuntos para reciprocidade
    following_map = {u["username"]: u for u in following_list}
    followers_map = {u["username"]: u for u in followers_list}

    following_set = set(following_map.keys())
    followers_set = set(followers_map.keys())

    mutual_set = following_set & followers_set
    unreciprocated_set = following_set - followers_set  # segue, mas nao segue de volta
    fans_set = followers_set - following_set  # segue, mas perfil nao segue de volta

    mutual_list = [u for u in following_list if u["username"] in mutual_set]
    unreciprocated_list = [
        u for u in following_list if u["username"] in unreciprocated_set
    ]
    fans_list = [u for u in followers_list if u["username"] in fans_set]

    # Seguidores em comum com voce (usuario autenticado)
    common_with_viewer = fetch_mutual_followers_with_viewer(
        user_id, cookies_path=cookies_path
    )

    # Seguidos recentes e gerais com ordem cronologica e status de reciprocidade
    recent_following: list[dict] = []
    for item in following_list:
        uname = item["username"]
        recent_following.append(
            {
                "order": item.get("order_index", 0),
                "username": uname,
                "full_name": item["full_name"],
                "follows_back": uname in followers_set,
                "relationship": "Mútuo (Segue de volta)"
                if uname in followers_set
                else "Não te segue de volta",
            }
        )

    # 4. Busca posts recentes para analise de engajamento
    if on_progress:
        on_progress(f"Buscando ultimos {posts_limit} posts para analise...", 45, 100)

    _, media_items = list_posts(
        clean_user, limit=posts_limit, cookies_path=cookies_path, on_progress=None
    )

    # Evita duplicatas de carrossel para analise de posts pais
    seen_posts: set[str] = set()
    unique_media: list[MediaItem] = []
    for m in media_items:
        parent_code = m.shortcode.split("_")[0]
        if parent_code in seen_posts:
            continue
        seen_posts.add(parent_code)
        unique_media.append(m)
        if len(unique_media) >= posts_limit:
            break

    total_posts = len(unique_media)
    posts_metrics: list[PostMetric] = []

    # Estruturas para agregacao por usuario
    user_likes: dict[str, int] = {}
    user_posts_liked: dict[str, set[str]] = {}
    user_comments: dict[str, int] = {}
    user_posts_commented: dict[str, set[str]] = {}
    user_names: dict[str, str] = {}

    total_likes_count = 0
    total_comments_count = 0

    if total_posts == 0:
        if on_progress:
            on_progress("Nenhum post publico encontrado para este perfil.", 70, 100)
    else:
        for idx, post in enumerate(unique_media, start=1):
            if on_progress:
                pct = 50 + int((idx / total_posts) * 35)
                on_progress(
                    f"Analisando engajamento do post {idx}/{total_posts} ({post.shortcode})...",
                    pct,
                    100,
                )

            mid = _resolve_numeric_media_id(post, s)
            likers = fetch_post_likers(mid, cookies_path)
            comments = fetch_post_comments(mid, limit=150, cookies_path=cookies_path)

            liker_unames: list[str] = []
            for l in likers:
                lu = l["username"]
                liker_unames.append(lu)
                user_likes[lu] = user_likes.get(lu, 0) + 1
                if lu not in user_posts_liked:
                    user_posts_liked[lu] = set()
                user_posts_liked[lu].add(post.shortcode)
                if l.get("full_name") and lu not in user_names:
                    user_names[lu] = l["full_name"]

            commenter_unames: list[str] = []
            for c in comments:
                cu = c["username"]
                commenter_unames.append(cu)
                user_comments[cu] = user_comments.get(cu, 0) + 1
                if cu not in user_posts_commented:
                    user_posts_commented[cu] = set()
                user_posts_commented[cu].add(post.shortcode)
                if c.get("full_name") and cu not in user_names:
                    user_names[cu] = c["full_name"]

            total_likes_count += len(likers)
            total_comments_count += len(comments)

            date_str = ""
            if post.taken_at > 0:
                date_str = time.strftime(
                    "%d/%m/%Y %H:%M", time.localtime(post.taken_at)
                )

            posts_metrics.append(
                PostMetric(
                    media_id=mid,
                    shortcode=post.shortcode,
                    url=post.url,
                    typename=post.typename,
                    caption=post.caption,
                    taken_at=post.taken_at,
                    date_str=date_str,
                    likes_count=len(likers),
                    comments_count=len(comments),
                    likers=liker_unames,
                    commenters=commenter_unames,
                )
            )
            time.sleep(0.3)

    # 5. Consolidacao e geracao dos rankings de engajamento
    if on_progress:
        on_progress("Calculando rankings e scores de engajamento...", 90, 100)

    all_engaged_users = set(user_likes.keys()) | set(user_comments.keys())
    engagements: list[UserEngagement] = []

    for uname in all_engaged_users:
        n_likes = user_likes.get(uname, 0)
        n_posts_liked = len(user_posts_liked.get(uname, set()))
        pct_liked = (n_posts_liked / total_posts * 100) if total_posts > 0 else 0.0

        n_comments = user_comments.get(uname, 0)
        n_posts_commented = len(user_posts_commented.get(uname, set()))
        pct_commented = (
            (n_posts_commented / total_posts * 100) if total_posts > 0 else 0.0
        )

        is_fol = uname in followers_set
        is_fng = uname in following_set
        is_mut = is_fol and is_fng

        if is_mut:
            rel = "Seguidor Mútuo"
        elif is_fol:
            rel = "Te segue (Fã)"
        elif is_fng:
            rel = "Você segue"
        else:
            rel = "Externo / Visitante"

        # Score ponderado: 1.0 por curtida + 2.5 por comentario
        score = (n_likes * 1.0) + (n_comments * 2.5)

        engagements.append(
            UserEngagement(
                username=uname,
                full_name=user_names.get(uname, ""),
                likes_count=n_likes,
                posts_liked_count=n_posts_liked,
                pct_posts_liked=round(pct_liked, 1),
                comments_count=n_comments,
                posts_commented_count=n_posts_commented,
                pct_posts_commented=round(pct_commented, 1),
                engagement_score=round(score, 2),
                relationship=rel,
                is_follower=is_fol,
                is_following=is_fng,
                is_mutual=is_mut,
            )
        )

    # Ordenacoes
    top_likers = sorted(
        [e for e in engagements if e.likes_count > 0],
        key=lambda x: (x.likes_count, x.pct_posts_liked, x.engagement_score),
        reverse=True,
    )
    top_commenters = sorted(
        [e for e in engagements if e.comments_count > 0],
        key=lambda x: (x.comments_count, x.pct_posts_commented, x.engagement_score),
        reverse=True,
    )
    super_engagers = sorted(
        engagements,
        key=lambda x: (x.engagement_score, x.likes_count, x.comments_count),
        reverse=True,
    )

    # 6. Resumo Executivo / KPIs
    reciprocity_rate = (
        (len(mutual_set) / len(following_set) * 100) if following_set else 0.0
    )
    avg_likes_per_post = (total_likes_count / total_posts) if total_posts > 0 else 0.0
    avg_comments_per_post = (
        (total_comments_count / total_posts) if total_posts > 0 else 0.0
    )

    kpis = {
        "target_username": clean_user,
        "target_full_name": full_name,
        "total_followers": len(followers_list),
        "total_following": len(following_list),
        "mutual_followers_count": len(mutual_set),
        "unreciprocated_following_count": len(unreciprocated_set),
        "fans_unfollowed_count": len(fans_set),
        "common_with_viewer_count": len(common_with_viewer),
        "reciprocity_rate_pct": round(reciprocity_rate, 1),
        "posts_analyzed_count": total_posts,
        "total_likes_mapped": total_likes_count,
        "total_comments_mapped": total_comments_count,
        "avg_likes_per_post": round(avg_likes_per_post, 1),
        "avg_comments_per_post": round(avg_comments_per_post, 1),
        "total_unique_engagers": len(all_engaged_users),
    }

    if on_progress:
        on_progress("Analise concluida com sucesso!", 100, 100)

    return InsightReport(
        target_username=clean_user,
        target_user_id=user_id,
        target_full_name=full_name,
        is_private=is_priv,
        analyzed_at=time.time(),
        total_followers_count=len(followers_list),
        total_following_count=len(following_list),
        total_posts_analyzed=total_posts,
        followers=followers_list,
        following=following_list,
        mutual_followers=mutual_list,
        unreciprocated_following=unreciprocated_list,
        fans_unfollowed=fans_list,
        recent_following=recent_following,
        posts_metrics=posts_metrics,
        top_likers=top_likers,
        top_commenters=top_commenters,
        super_engagers=super_engagers,
        summary_kpis=kpis,
        common_with_viewer=common_with_viewer,
    )
