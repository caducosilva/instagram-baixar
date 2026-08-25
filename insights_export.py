"""Exportacao de relatorios analiticos do Instagram para Excel (.xlsx) e CSVs."""

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from insights_engine import InsightReport


def export_insights_to_excel(
    report: InsightReport,
    output_path: Path | None = None,
) -> Path:
    """Gera um arquivo Excel completo com multiplas abas estilizadas."""
    from downloader import DEFAULT_OUT, safe_username

    safe_name = safe_username(report.target_username)
    if output_path is None:
        ts = time.strftime("%Y%m%d_%H%M%S", time.localtime(report.analyzed_at))
        out_dir = DEFAULT_OUT / f"insights_@{safe_name}"
        out_dir.mkdir(parents=True, exist_ok=True)
        output_path = out_dir / f"insights_{safe_name}_{ts}.xlsx"
    else:
        output_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Montagem dos DataFrames
    # Resumo Geral
    kpis = report.summary_kpis
    df_resumo = pd.DataFrame(
        [
            {"Métrica / Indicador": "Perfil Analisado", "Valor": f"@{report.target_username}"},
            {"Métrica / Indicador": "Nome Completo", "Valor": report.target_full_name},
            {"Métrica / Indicador": "Data da Análise", "Valor": time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(report.analyzed_at))},
            {"Métrica / Indicador": "Total de Seguidores Mapeados", "Valor": kpis.get("total_followers", 0)},
            {"Métrica / Indicador": "Total de Seguidos Mapeados", "Valor": kpis.get("total_following", 0)},
            {"Métrica / Indicador": "Seguidores Mútuos (Ambos se seguem)", "Valor": kpis.get("mutual_followers_count", 0)},
            {"Métrica / Indicador": "Não te Seguem de Volta (Unreciprocated)", "Valor": kpis.get("unreciprocated_following_count", 0)},
            {"Métrica / Indicador": "Fãs (Te seguem, você não segue)", "Valor": kpis.get("fans_unfollowed_count", 0)},
            {"Métrica / Indicador": "Taxa de Reciprocidade (%)", "Valor": f"{kpis.get('reciprocity_rate_pct', 0.0)}%"},
            {"Métrica / Indicador": "Posts Analisados", "Valor": kpis.get("posts_analyzed_count", 0)},
            {"Métrica / Indicador": "Total de Curtidas Mapeadas", "Valor": kpis.get("total_likes_mapped", 0)},
            {"Métrica / Indicador": "Total de Comentários Mapeados", "Valor": kpis.get("total_comments_mapped", 0)},
            {"Métrica / Indicador": "Média de Curtidas / Post", "Valor": kpis.get("avg_likes_per_post", 0.0)},
            {"Métrica / Indicador": "Média de Comentários / Post", "Valor": kpis.get("avg_comments_per_post", 0.0)},
            {"Métrica / Indicador": "Usuários Únicos que Engajaram", "Valor": kpis.get("total_unique_engagers", 0)},
        ]
    )

    # Top Curtidores
    df_top_likers = pd.DataFrame(
        [
            {
                "Posição": idx,
                "Usuário": f"@{u.username}",
                "Nome Completo": u.full_name,
                "Total de Curtidas": u.likes_count,
                "Posts Curtidos": u.posts_liked_count,
                "% Presença nos Posts": f"{u.pct_posts_liked}%",
                "Relação Social": u.relationship,
                "É Seguidor Mútuo?": "Sim" if u.is_mutual else "Não",
                "Te Segue?": "Sim" if u.is_follower else "Não",
                "Você Segue?": "Sim" if u.is_following else "Não",
            }
            for idx, u in enumerate(report.top_likers, start=1)
        ]
    )

    # Top Comentadores
    df_top_commenters = pd.DataFrame(
        [
            {
                "Posição": idx,
                "Usuário": f"@{u.username}",
                "Nome Completo": u.full_name,
                "Total de Comentários": u.comments_count,
                "Posts Comentados": u.posts_commented_count,
                "% Presença nos Posts": f"{u.pct_posts_commented}%",
                "Relação Social": u.relationship,
                "É Seguidor Mútuo?": "Sim" if u.is_mutual else "Não",
            }
            for idx, u in enumerate(report.top_commenters, start=1)
        ]
    )

    # Super Engajadores
    df_super_engagers = pd.DataFrame(
        [
            {
                "Posição": idx,
                "Usuário": f"@{u.username}",
                "Nome Completo": u.full_name,
                "Score de Engajamento": u.engagement_score,
                "Curtidas": u.likes_count,
                "Comentários": u.comments_count,
                "% Posts Curtidos": f"{u.pct_posts_liked}%",
                "% Posts Comentados": f"{u.pct_posts_commented}%",
                "Relação Social": u.relationship,
            }
            for idx, u in enumerate(report.super_engagers[:200], start=1)
        ]
    )

    # Seguidores Mútuos
    df_mutuos = pd.DataFrame(
        [
            {
                "Ordem": idx,
                "Usuário": f"@{u['username']}",
                "Nome Completo": u.get("full_name", ""),
                "Conta Privada?": "Sim" if u.get("is_private") else "Não",
                "Verificado?": "Sim" if u.get("is_verified") else "Não",
                "URL do Perfil": f"https://www.instagram.com/{u['username']}/",
            }
            for idx, u in enumerate(report.mutual_followers, start=1)
        ]
    )

    # Não te Seguem de Volta
    df_nao_seguem = pd.DataFrame(
        [
            {
                "Ordem": idx,
                "Usuário": f"@{u['username']}",
                "Nome Completo": u.get("full_name", ""),
                "Conta Privada?": "Sim" if u.get("is_private") else "Não",
                "Verificado?": "Sim" if u.get("is_verified") else "Não",
                "URL do Perfil": f"https://www.instagram.com/{u['username']}/",
            }
            for idx, u in enumerate(report.unreciprocated_following, start=1)
        ]
    )

    # Fãs (Não seguidos de volta)
    df_fas = pd.DataFrame(
        [
            {
                "Ordem": idx,
                "Usuário": f"@{u['username']}",
                "Nome Completo": u.get("full_name", ""),
                "Conta Privada?": "Sim" if u.get("is_private") else "Não",
                "Verificado?": "Sim" if u.get("is_verified") else "Não",
                "URL do Perfil": f"https://www.instagram.com/{u['username']}/",
            }
            for idx, u in enumerate(report.fans_unfollowed, start=1)
        ]
    )

    # Seguidos Recentes
    df_recent_following = pd.DataFrame(
        [
            {
                "Ordem": item.get("order", idx),
                "Usuário": f"@{item['username']}",
                "Nome Completo": item.get("full_name", ""),
                "Segue de Volta?": "Sim" if item.get("follows_back") else "Não",
                "Status": item.get("relationship", ""),
                "URL do Perfil": f"https://www.instagram.com/{item['username']}/",
            }
            for idx, item in enumerate(report.recent_following, start=1)
        ]
    )

    # Métricas dos Posts
    df_posts = pd.DataFrame(
        [
            {
                "Post Nº": idx,
                "Código": p.shortcode,
                "Data/Hora": p.date_str,
                "Tipo": p.typename,
                "Total Curtidas": p.likes_count,
                "Total Comentários": p.comments_count,
                "Legenda (Início)": p.caption[:100],
                "URL do Post": p.url,
            }
            for idx, p in enumerate(report.posts_metrics, start=1)
        ]
    )

    # Seguidores em Comum com a Conta Autenticada
    df_common = pd.DataFrame(
        [
            {
                "Ordem": idx,
                "Usuário": f"@{u['username']}",
                "Nome Completo": u.get("full_name", ""),
                "Conta Privada?": "Sim" if u.get("is_private") else "Não",
                "Verificado?": "Sim" if u.get("is_verified") else "Não",
                "URL do Perfil": f"https://www.instagram.com/{u['username']}/",
            }
            for idx, u in enumerate(report.common_with_viewer, start=1)
        ]
    )

    # 2. Gravação no Excel com formatação openpyxl
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df_resumo.to_excel(writer, sheet_name="Resumo_Geral", index=False)
        df_super_engagers.to_excel(writer, sheet_name="Super_Engajadores", index=False)
        df_top_likers.to_excel(writer, sheet_name="Top_Curtidores", index=False)
        df_top_commenters.to_excel(writer, sheet_name="Top_Comentadores", index=False)
        df_mutuos.to_excel(writer, sheet_name="Seguidores_Mutuos", index=False)
        df_nao_seguem.to_excel(writer, sheet_name="Nao_Seguem_De_Volta", index=False)
        df_fas.to_excel(writer, sheet_name="Fas_Nao_Seguidos", index=False)
        df_recent_following.to_excel(writer, sheet_name="Seguidos_Recentes", index=False)
        if not df_common.empty:
            df_common.to_excel(writer, sheet_name="Em_Comum_Com_Voce", index=False)
        df_posts.to_excel(writer, sheet_name="Metricas_Posts", index=False)

        # Formatação visual das abas
        from openpyxl.styles import Alignment, Font, PatternFill

        header_fill = PatternFill(
            start_color="1F2937", end_color="1F2937", fill_type="solid"
        )
        header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
        cell_font = Font(name="Segoe UI", size=10)

        for sheet_name in writer.sheets:
            ws = writer.sheets[sheet_name]
            ws.views.sheetView[0].showGridLines = True

            for col_idx, col in enumerate(ws.columns, 1):
                max_len = 0
                col_letter = col[0].column_letter
                for cell in col:
                    if cell.row == 1:
                        cell.fill = header_fill
                        cell.font = header_font
                        cell.alignment = Alignment(horizontal="center", vertical="center")
                    else:
                        cell.font = cell_font
                    val_str = str(cell.value or "")
                    if len(val_str) > max_len:
                        max_len = len(val_str)
                ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    return output_path


def export_insights_to_csvs(
    report: InsightReport,
    output_dir: Path | None = None,
) -> dict[str, Path]:
    """Gera arquivos CSV separados e estruturados em UTF-8 com BOM."""
    from downloader import DEFAULT_OUT, safe_username

    safe_name = safe_username(report.target_username)
    if output_dir is None:
        ts = time.strftime("%Y%m%d_%H%M%S", time.localtime(report.analyzed_at))
        output_dir = DEFAULT_OUT / f"insights_@{safe_name}" / f"csvs_{ts}"
    output_dir.mkdir(parents=True, exist_ok=True)

    kpis = report.summary_kpis
    csv_map: dict[str, pd.DataFrame] = {
        "00_resumo_geral.csv": pd.DataFrame(
            [
                {"Indicador": k, "Valor": v} for k, v in kpis.items()
            ]
        ),
        "01_top_curtidores.csv": pd.DataFrame(
            [
                {
                    "posicao": idx,
                    "username": u.username,
                    "full_name": u.full_name,
                    "likes_count": u.likes_count,
                    "posts_liked_count": u.posts_liked_count,
                    "pct_posts_liked": u.pct_posts_liked,
                    "relationship": u.relationship,
                    "is_mutual": u.is_mutual,
                }
                for idx, u in enumerate(report.top_likers, start=1)
            ]
        ),
        "02_top_comentadores.csv": pd.DataFrame(
            [
                {
                    "posicao": idx,
                    "username": u.username,
                    "full_name": u.full_name,
                    "comments_count": u.comments_count,
                    "posts_commented_count": u.posts_commented_count,
                    "pct_posts_commented": u.pct_posts_commented,
                    "relationship": u.relationship,
                }
                for idx, u in enumerate(report.top_commenters, start=1)
            ]
        ),
        "03_super_engajadores.csv": pd.DataFrame(
            [
                {
                    "posicao": idx,
                    "username": u.username,
                    "full_name": u.full_name,
                    "engagement_score": u.engagement_score,
                    "likes_count": u.likes_count,
                    "comments_count": u.comments_count,
                    "relationship": u.relationship,
                }
                for idx, u in enumerate(report.super_engagers, start=1)
            ]
        ),
        "04_seguidores_mutuos.csv": pd.DataFrame(
            [
                {
                    "username": u["username"],
                    "full_name": u.get("full_name", ""),
                    "is_private": u.get("is_private", False),
                    "is_verified": u.get("is_verified", False),
                }
                for u in report.mutual_followers
            ]
        ),
        "04b_em_comum_com_voce.csv": pd.DataFrame(
            [
                {
                    "username": u["username"],
                    "full_name": u.get("full_name", ""),
                    "is_private": u.get("is_private", False),
                    "is_verified": u.get("is_verified", False),
                }
                for u in report.common_with_viewer
            ]
        ),
        "05_nao_te_seguem_de_volta.csv": pd.DataFrame(
            [
                {
                    "username": u["username"],
                    "full_name": u.get("full_name", ""),
                    "is_private": u.get("is_private", False),
                    "is_verified": u.get("is_verified", False),
                }
                for u in report.unreciprocated_following
            ]
        ),
        "06_fas_nao_seguidos.csv": pd.DataFrame(
            [
                {
                    "username": u["username"],
                    "full_name": u.get("full_name", ""),
                    "is_private": u.get("is_private", False),
                    "is_verified": u.get("is_verified", False),
                }
                for u in report.fans_unfollowed
            ]
        ),
        "07_seguidos_recentes.csv": pd.DataFrame(
            [
                {
                    "order": item.get("order", idx),
                    "username": item["username"],
                    "full_name": item.get("full_name", ""),
                    "follows_back": item.get("follows_back", False),
                    "status": item.get("relationship", ""),
                }
                for idx, item in enumerate(report.recent_following, start=1)
            ]
        ),
        "08_metricas_posts.csv": pd.DataFrame(
            [
                {
                    "shortcode": p.shortcode,
                    "date": p.date_str,
                    "typename": p.typename,
                    "likes_count": p.likes_count,
                    "comments_count": p.comments_count,
                    "url": p.url,
                    "caption": p.caption,
                }
                for p in report.posts_metrics
            ]
        ),
    }

    result_paths: dict[str, Path] = {}
    for filename, df in csv_map.items():
        file_path = output_dir / filename
        df.to_csv(file_path, index=False, encoding="utf-8-sig")
        result_paths[filename] = file_path

    return result_paths
