import pygame
import os
import pygame

_PANEL_FONTS = {}

def _get_panel_fonts():
    if not _PANEL_FONTS:
        base_dir = os.path.dirname(os.path.abspath(__file__))

        def load_cp(filename, size, bold=True):
            path = os.path.join(base_dir, "fonts", filename)
            if os.path.exists(path):
                return pygame.font.Font(path, size)
            return pygame.font.SysFont("bahnschrift", size, bold=bold)

        _PANEL_FONTS["header"] = load_cp("ChakraPetch-Bold.ttf", 20, bold=True)
        _PANEL_FONTS["section"] = load_cp("ChakraPetch-SemiBold.ttf", 12, bold=True)
        _PANEL_FONTS["body"] = load_cp("ChakraPetch-Medium.ttf", 13, bold=False)
        _PANEL_FONTS["kpi_val"] = pygame.font.SysFont("consolas", 17, bold=True)
        _PANEL_FONTS["kpi_lbl"] = load_cp("ChakraPetch-Medium.ttf", 11, bold=False)
        _PANEL_FONTS["mono"] = pygame.font.SysFont("consolas", 14, bold=True)
        _PANEL_FONTS["mono_sm"] = pygame.font.SysFont("consolas", 12)
        _PANEL_FONTS["badge"] = load_cp("ChakraPetch-Bold.ttf", 11, bold=True)
    return _PANEL_FONTS



def draw_button(screen, font, rect, label, fill=(70, 70, 80), text_color=(255, 255, 255), selected=False):
    outline = (255, 255, 255) if selected else (40, 40, 50)
    pygame.draw.rect(screen, fill, rect, border_radius=6)
    pygame.draw.rect(screen, outline, rect, width=2 if not selected else 3, border_radius=6)
    text = font.render(label, True, text_color)
    screen.blit(text, text.get_rect(center=rect.center))

def draw_text_with_outline(surface, font, text, color, outline_color, pos, align="center"):
    text_surf = font.render(text, True, color)
    outline_surf = font.render(text, True, outline_color)
    rect = text_surf.get_rect()
    setattr(rect, align, pos)
    
    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)]:
        surface.blit(outline_surf, (rect.x + dx, rect.y + dy))
    surface.blit(text_surf, rect)

def draw_character_hud(surface, font_title, font_stats, pos, current_hp, max_hp, current_sp, max_sp, title="PLAYER", subtitle="Warrior", is_right_aligned=False, atk_buff_turns=0, def_buff_turns=0):
    # Dimensioni coerenti
    bar_w, bar_h = 240, 18
    diamond_size = 14
    diamond_spacing = 6
    padding = 16

    sp_total_w = max_sp * (diamond_size + diamond_spacing) - diamond_spacing
    content_w = max(bar_w, sp_total_w + 40)
    box_w = content_w + padding * 2
    box_h = 92
    
    x, y = pos
    if is_right_aligned:
        x -= box_w

    # 1. Card tattica ad angoli netti coerente col resto della UI
    panel_surf = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
    pygame.draw.rect(panel_surf, (16, 15, 22, 225), (0, 0, box_w, box_h), border_radius=2)
    pygame.draw.rect(panel_surf, (58, 55, 72, 240), (0, 0, box_w, box_h), width=2, border_radius=2)
    accent_top = (75, 175, 235) if not is_right_aligned else (225, 80, 65)
    pygame.draw.rect(panel_surf, accent_top, (0, 0, box_w, 3))
    surface.blit(panel_surf, (x, y))

    # 2. Header: Titolo ironico a contrasto
    title_color = (100, 200, 255) if not is_right_aligned else (255, 90, 90)
    title_pos = (x + box_w - padding, y + 14) if is_right_aligned else (x + padding, y + 14)
    align_side = "topright" if is_right_aligned else "topleft"
    
    full_title = f"{title} [{subtitle}]"
    draw_text_with_outline(surface, font_title, full_title, title_color, (5, 5, 10), title_pos, align=align_side)

    # --- DISEGNO INDICATORI BUFF ---
    buffs = []
    if def_buff_turns > 0: buffs.append(("^ DEF", (100, 200, 255)))
    if atk_buff_turns > 0: buffs.append(("^ ATK", (255, 100, 100)))
    
    b_offset = 0
    for b_text, b_col in buffs:
        b_surf = font_stats.render(b_text, True, b_col)
        if not is_right_aligned:
            bx = x + box_w - padding - b_offset - b_surf.get_width()
        else:
            bx = x + padding + b_offset
        surface.blit(b_surf, (bx, y + 18))
        b_offset += b_surf.get_width() + 10
    # -------------------------------

    # 3. Barra HP con bordo metallico e sfumatura
    bar_x = x + (box_w - bar_w - padding) if is_right_aligned else x + padding
    bar_y = y + 42
    bar_rect = pygame.Rect(bar_x, bar_y, bar_w, bar_h)
    
    pygame.draw.rect(surface, (60, 20, 20), bar_rect, border_radius=5)
    
    ratio = max(0.0, min(1.0, current_hp / max_hp)) if max_hp > 0 else 0
    fill_w = int(bar_w * ratio)
    if fill_w > 0:
        fill_rect = pygame.Rect(bar_x, bar_y, fill_w, bar_h)
        col = (46, 204, 113) if ratio > 0.5 else (241, 196, 15) if ratio > 0.25 else (231, 76, 60)
        pygame.draw.rect(surface, col, fill_rect, border_radius=5)
        pygame.draw.rect(surface, (255, 255, 255, 70), (bar_x, bar_y, fill_w, 4), border_radius=2)
        
    pygame.draw.rect(surface, (80, 95, 120), bar_rect, width=2, border_radius=5)
    
    # Valore HP numerico al centro
    hp_text = f"{max(0, current_hp)}/{max_hp}"
    draw_text_with_outline(surface, font_stats, hp_text, (255, 255, 255), (0, 0, 0), bar_rect.center, align="center")

    # 4. Rombi SP perfettamente allineati
    sp_y = y + 68
    lbl_pos = (x + box_w - padding, sp_y) if is_right_aligned else (x + padding, sp_y)
    draw_text_with_outline(surface, font_stats, "SP", (180, 195, 215), (0, 0, 0), lbl_pos, align=align_side)

    diamonds_start_x = (x + box_w - padding - 28 - sp_total_w) if is_right_aligned else (x + padding + 28)
    is_ready = current_sp >= max_sp and max_sp > 0
    
    for i in range(max_sp):
        dx = diamonds_start_x + i * (diamond_size + diamond_spacing)
        cy = sp_y + 8
        half = diamond_size // 2
        pts = [
            (dx, cy),
            (dx + half, cy - half),
            (dx + diamond_size, cy),
            (dx + half, cy + half)
        ]
        
        if i < current_sp:
            f_col = (255, 215, 0) if is_ready else (0, 220, 255)
            b_col = (255, 245, 180) if is_ready else (180, 245, 255)
            pygame.draw.polygon(surface, f_col, pts)
            pygame.draw.polygon(surface, b_col, pts, width=1)
        else:
            pygame.draw.polygon(surface, (25, 30, 40), pts)
            pygame.draw.polygon(surface, (60, 70, 85), pts, width=1)

def draw_hp_bar(surface, font, x, y, current_hp, max_hp, label="Player", width=280, height=22):
    # 1. Nome del combattente con outline per stacco assoluto
    name_pos = (x + 2, y - 14)
    draw_text_with_outline(surface, font, label.upper(), (235, 235, 245), (10, 10, 15), name_pos, align="bottomleft")
    
    # 2. Cornice esterna e fondo ferite
    bar_rect = pygame.Rect(x, y, width, height)
    border_rect = pygame.Rect(x - 2, y - 2, width + 4, height + 4)
    
    pygame.draw.rect(surface, (18, 20, 28), border_rect, border_radius=4)
    pygame.draw.rect(surface, (80, 20, 20), bar_rect, border_radius=3)  # Fondo rosso scuro (danno)

    # 3. Calcolo ampiezza e sfumatura dinamica
    ratio = max(0.0, min(1.0, current_hp / max_hp)) if max_hp > 0 else 0
    fill_width = int(width * ratio)
    
    if fill_width > 0:
        fill_rect = pygame.Rect(x, y, fill_width, height)
        
        # Colore reattivo: Verde brillante -> Giallo/Ambra -> Rosso allarme
        if ratio > 0.55:
            base_col = (46, 204, 113)
            light_col = (115, 230, 160)
        elif ratio > 0.25:
            base_col = (241, 196, 15)
            light_col = (247, 220, 111)
        else:
            base_col = (231, 76, 60)
            light_col = (241, 148, 138)
            
        pygame.draw.rect(surface, base_col, fill_rect, border_radius=3)
        # Riflesso lucido superiore (effetto 3D arcade)
        highlight_rect = pygame.Rect(x, y, fill_width, max(2, height // 3))
        pygame.draw.rect(surface, light_col, highlight_rect, border_radius=2)
        
    # Bordo metallico rifinito
    pygame.draw.rect(surface, (70, 80, 100), border_rect, width=2, border_radius=4)
    
    # 4. Numeri HP dentro la barra al centro
    hp_text = f"{max(0, current_hp)} / {max_hp}"
    draw_text_with_outline(surface, font, hp_text, (255, 255, 255), (0, 0, 0), bar_rect.center, align="center")

def draw_sp_indicators(surface, font, x, y, current_sp, max_sp, block_size=18, spacing=6):
    # Etichetta SP
    draw_text_with_outline(surface, font, "SP", (210, 220, 235), (10, 10, 15), (x, y + 2), align="topleft")
    
    start_x = x + 38
    is_fully_charged = current_sp >= max_sp and max_sp > 0
    
    for i in range(max_sp):
        diamond_x = start_x + (i * (block_size + spacing))
        cy = y + 10
        half = block_size // 2
        
        points = [
            (diamond_x, cy),
            (diamond_x + half, cy - half),
            (diamond_x + block_size, cy),
            (diamond_x + half, cy + half)
        ]
        
        if i < current_sp:
            # Pieno: Oro se pronto alla Special, altrimenti Ciano magico intenso
            fill_col = (255, 215, 0) if is_fully_charged else (0, 210, 255)
            border_col = (255, 245, 180) if is_fully_charged else (180, 245, 255)
            
            pygame.draw.polygon(surface, fill_col, points)
            pygame.draw.polygon(surface, border_col, points, width=1)
            
            # Punto luce interno per dare brillantezza
            core_pts = [
                (diamond_x + 3, cy),
                (diamond_x + half, cy - half + 3),
                (diamond_x + block_size - 3, cy),
                (diamond_x + half, cy + half - 3)
            ]
            pygame.draw.polygon(surface, (255, 255, 255), core_pts)
        else:
            # Vuoto: intaglio scuro con profilo visibile
            pygame.draw.polygon(surface, (20, 24, 32), points)
            pygame.draw.polygon(surface, (55, 65, 80), points, width=1)



_PANEL_FONTS = {}

def _get_panel_fonts():
    if not _PANEL_FONTS:
        _PANEL_FONTS["header"] = pygame.font.SysFont("segoeui", 19, bold=True)
        _PANEL_FONTS["section"] = pygame.font.SysFont("segoeui", 12, bold=True)
        _PANEL_FONTS["body"] = pygame.font.SysFont("segoeui", 13)
        _PANEL_FONTS["kpi_val"] = pygame.font.SysFont("consolas", 17, bold=True)
        _PANEL_FONTS["kpi_lbl"] = pygame.font.SysFont("segoeui", 11)
        _PANEL_FONTS["mono"] = pygame.font.SysFont("consolas", 14, bold=True)
        _PANEL_FONTS["mono_sm"] = pygame.font.SysFont("consolas", 12)
        _PANEL_FONTS["badge"] = pygame.font.SysFont("segoeui", 11, bold=True)
    return _PANEL_FONTS


def _count_dag_nodes_fast(root_node):
    if root_node is None:
        return 0
    visited = set()
    stack = [root_node]
    while stack:
        n = stack.pop()
        if n not in visited:
            visited.add(n)
            for _, _, _, child in n.transitions:
                if child not in visited:
                    stack.append(child)
    return len(visited)


def _wrap_text(font, text, max_width):
    words = text.split(" ")
    lines, curr = [], ""
    for w in words:
        test = f"{curr} {w}".strip()
        if font.size(test)[0] <= max_width:
            curr = test
        else:
            if curr:
                lines.append(curr)
            curr = w
    if curr:
        lines.append(curr)
    return lines or [""]


def _draw_card(surface, rect, accent_color=None, bg=(20, 24, 34), border=(42, 52, 72)):
    pygame.draw.rect(surface, bg, rect, border_radius=8)
    pygame.draw.rect(surface, border, rect, width=1, border_radius=8)
    if accent_color:
        accent_rect = pygame.Rect(rect.x, rect.y + 6, 3, rect.height - 12)
        pygame.draw.rect(surface, accent_color, accent_rect, border_radius=2)


def draw_findme_panel(surface, rect, font_title, font_small, selected_ai, logic_ai, user_predictor, vitamin_client, state, waiting_for_ai):
    f = _get_panel_fonts()

    ACTION_BAR_COLORS = {
        "ATTACK":  (215, 75, 75),
        "DEFEND":  (70, 155, 225),
        "COUNTER": (225, 185, 60),
        "BUFF":    (160, 95, 215),
        "SPECIAL": (245, 95, 55),
    }
    
    ACTION_DISPLAY = {"COUNTER": "BREAK"}

    # Sfondo pannello e separatore netto dall'arena
    pygame.draw.rect(surface, (16, 15, 20), rect)
    pygame.draw.line(surface, (62, 58, 78), (rect.x, rect.y), (rect.x, rect.bottom), 2)

    # 1. HEADER BAR
    header_rect = pygame.Rect(rect.x + 2, rect.y, rect.width - 2, 62)
    pygame.draw.rect(surface, (20, 19, 27), header_rect)
    pygame.draw.line(surface, (225, 175, 70), (rect.x + 2, header_rect.bottom), (rect.right, header_rect.bottom), 1)

    px = rect.x + 16
    pw = rect.width - 32

    surface.blit(f["header"].render("FINDME ENGINE", True, (240, 244, 252)), (px, rect.y + 11))
    surface.blit(f["kpi_lbl"].render(f"Active Core: {selected_ai}", True, (135, 150, 175)), (px, rect.y + 37))

    is_thinking = waiting_for_ai or (logic_ai is not None and getattr(logic_ai, "is_thinking", False))
    if selected_ai == "Behavior Tree":
        status_txt, status_col, badge_bg = "SCRIPTED", (165, 175, 190), (30, 35, 45)
    elif is_thinking:
        status_txt, status_col, badge_bg = "VERIFYING", (255, 195, 65), (48, 38, 18)
    else:
        status_txt, status_col, badge_bg = "VERIFIED", (70, 215, 135), (18, 45, 32)

    txt_w = f["badge"].size(status_txt)[0]
    badge_w = txt_w + 26
    badge_rect = pygame.Rect(rect.right - 16 - badge_w, rect.y + 19, badge_w, 24)
    pygame.draw.rect(surface, badge_bg, badge_rect, border_radius=12)
    pygame.draw.rect(surface, status_col, badge_rect, width=1, border_radius=12)
    pygame.draw.circle(surface, status_col, (badge_rect.x + 11, badge_rect.centery), 3)
    surface.blit(f["badge"].render(status_txt, True, status_col), (badge_rect.x + 19, badge_rect.y + 4))

    y = header_rect.bottom + 14

    if selected_ai == "Behavior Tree":
        card = pygame.Rect(px, y, pw, 72)
        _draw_card(surface, card, accent_color=(120, 130, 150))
        info = _wrap_text(f["body"], "Deterministic Behavior Tree baseline. Formal CTL synthesis and ViTAMiN verification are disabled.", pw - 24)
        ty = y + 14
        for line in info:
            surface.blit(f["body"].render(line, True, (165, 175, 195)), (px + 14, ty))
            ty += 19
        return

    # 2. SYNTHESIZED CTL GOAL
    surface.blit(f["section"].render("SYNTHESIZED CTL GOAL", True, (120, 140, 170)), (px, y))
    y += 18

    active_form = getattr(logic_ai, "last_formula", None) or "Waiting for synthesis..."
    form_lines = _wrap_text(f["mono"], active_form, pw - 24)
    box_h = max(40, len(form_lines) * 18 + 18)
    _draw_card(surface, pygame.Rect(px, y, pw, box_h), accent_color=(75, 195, 245))

    fy = y + 10
    for fl in form_lines:
        surface.blit(f["mono"].render(fl, True, (140, 232, 255)), (px + 13, fy))
        fy += 18
    y += box_h + 14

    # 3. PLAYER MODEL (UserPredictor)
    ctx = user_predictor._get_context(state.player).replace("_", " ").upper()
    surface.blit(f["section"].render("PLAYER MODEL", True, (120, 140, 170)), (px, y))
    ctx_s = f["badge"].render(ctx, True, (145, 165, 200))
    surface.blit(ctx_s, (rect.right - 16 - ctx_s.get_width(), y))
    y += 18

    dist = sorted(user_predictor.get_distribution(state.player).items(), key=lambda x: x[1], reverse=True)
    opp_h = len(dist) * 22 + 16
    _draw_card(surface, pygame.Rect(px, y, pw, opp_h), accent_color=(110, 135, 235))

    oy = y + 10
    for act, prob in dist:
        act_name = act.name
        disp_name = ACTION_DISPLAY.get(act_name, act_name)
        bar_col = ACTION_BAR_COLORS.get(act_name, (95, 165, 240))
        surface.blit(f["mono_sm"].render(f"{disp_name:<7}", True, (205, 215, 230)), (px + 12, oy + 1))

        bar_x = px + 76
        bar_w = pw - 134
        pygame.draw.rect(surface, (28, 34, 48), (bar_x, oy + 4, bar_w, 9), border_radius=4)
        fill_w = max(4, int(bar_w * prob)) if prob > 0 else 0
        if fill_w > 0:
            pygame.draw.rect(surface, bar_col, (bar_x, oy + 4, fill_w, 9), border_radius=4)

        pct_s = f["mono_sm"].render(f"{prob * 100:4.1f}%", True, (185, 198, 218))
        surface.blit(pct_s, (bar_x + bar_w + 8, oy + 1))
        oy += 22
    y += opp_h + 14

    # 4. VITAMIN & KRIPKE DAG (Griglia 2x2 KPI)
    surface.blit(f["section"].render("VITAMIN VERIFIER & KRIPKE DAG", True, (120, 140, 170)), (px, y))
    y += 18

    tree = getattr(logic_ai, "horizon_tree", None)
    n_nodes = _count_dag_nodes_fast(tree)
    p_r = state.player.hp / state.player.stats["max_hp"]
    n_r = state.npc.hp / state.npc.stats["max_hp"]
    depth = 3 if (p_r <= 0.5 or n_r <= 0.5) else 2

    gap = 8
    tile_w = (pw - gap) // 2
    tile_h = 44
    kpis = [
        (f"Depth {depth}", "HORIZON", (140, 210, 255)),
        (f"{n_nodes}", "DAG NODES", (140, 210, 255)),
        (f"{vitamin_client.cache_hits}", "CACHE HITS", (85, 215, 145)),
        (f"{vitamin_client.api_calls}", "HTTP CALLS", (235, 185, 80)),
    ]
    for idx, (val, lbl, col) in enumerate(kpis):
        tx = px + (idx % 2) * (tile_w + gap)
        ty = y + (idx // 2) * (tile_h + gap)
        _draw_card(surface, pygame.Rect(tx, ty, tile_w, tile_h))
        surface.blit(f["kpi_val"].render(val, True, col), (tx + 12, ty + 6))
        surface.blit(f["kpi_lbl"].render(lbl, True, (125, 140, 165)), (tx + 12, ty + 25))
    y += (tile_h * 2) + gap + 14

    # 5. VERIFIED ACTION PLAN (Timeline verticale)
    surface.blit(f["section"].render("VERIFIED ACTION PLAN", True, (120, 140, 170)), (px, y))
    y += 18

    plan = getattr(logic_ai, "current_plan", [])
    if not plan:
        _draw_card(surface, pygame.Rect(px, y, pw, 38), accent_color=(90, 100, 120))
        surface.blit(f["body"].render("Re-planning on next turn...", True, (135, 148, 170)), (px + 14, y + 10))
        y += 50
    else:
        shown = plan[:3]
        plan_h = len(shown) * 44 + 12
        _draw_card(surface, pygame.Rect(px, y, pw, plan_h), accent_color=(240, 195, 70))

        sy = y + 10
        dot_x = px + 20
        for i, step in enumerate(shown):
            exp_p = step.get("expected_player_action")
            exp_p_raw = exp_p.name if hasattr(exp_p, "name") else str(exp_p)
            exp_p_name = ACTION_DISPLAY.get(exp_p_raw, exp_p_raw)

            npc_a = step.get("npc_action")
            npc_a_raw = npc_a.name if hasattr(npc_a, "name") else str(npc_a)
            npc_a_name = ACTION_DISPLAY.get(npc_a_raw, npc_a_raw)
            prob = step.get("probability", 0.0) * 100

            # Linea verticale della timeline tra i passi
            if i < len(shown) - 1:
                pygame.draw.line(surface, (65, 78, 102), (dot_x, sy + 14), (dot_x, sy + 46), 1)
            dot_col = (245, 200, 75) if i == 0 else (105, 120, 148)
            pygame.draw.circle(surface, dot_col, (dot_x, sy + 10), 4)

            s1 = f"Step {i+1}  •  If P={exp_p_name} ({prob:.0f}%)"
            surface.blit(f["kpi_lbl"].render(s1, True, (165, 178, 200)), (dot_x + 14, sy + 2))

            # Badge colorato per l'azione dell'NPC
            act_col = ACTION_BAR_COLORS.get(npc_a_raw, (240, 200, 80))
            surface.blit(f["mono_sm"].render("NPC ->", True, (130, 145, 170)), (dot_x + 14, sy + 19))
            ab_w = f["badge"].size(npc_a_name)[0] + 14
            ab_rect = pygame.Rect(dot_x + 64, sy + 17, ab_w, 18)
            pygame.draw.rect(surface, (28, 34, 48), ab_rect, border_radius=4)
            pygame.draw.rect(surface, act_col, ab_rect, width=1, border_radius=4)
            surface.blit(f["badge"].render(npc_a_name, True, act_col), (ab_rect.x + 7, ab_rect.y + 1))

            sy += 44
        y += plan_h + 14

    # 6. ACTIVE STATE PROPS (Pill tags)
    if tree and hasattr(tree, "atomic_props") and y < rect.bottom - 70:
        surface.blit(f["section"].render("ACTIVE STATE PROPOSITIONS", True, (120, 140, 170)), (px, y))
        y += 20

        cx, cy = px, y
        props = sorted(tree.atomic_props) if tree.atomic_props else ["None"]
        for prop in props:
            tag_w = f["mono_sm"].size(prop)[0] + 16
            if cx + tag_w > rect.right - 16:
                cx = px
                cy += 24
            if cy > rect.bottom - 52:
                break
            tag_rect = pygame.Rect(cx, cy, tag_w, 20)
            pygame.draw.rect(surface, (24, 31, 46), tag_rect, border_radius=10)
            pygame.draw.rect(surface, (58, 74, 102), tag_rect, width=1, border_radius=10)
            surface.blit(f["mono_sm"].render(prop, True, (185, 205, 232)), (cx + 8, cy + 3))
            cx += tag_w + 6

    # 7. FOOTER DISCRETO CON SCORCIATOIE
    foot_y = rect.bottom - 30
    pygame.draw.line(surface, (34, 42, 60), (px, foot_y - 6), (px + pw, foot_y - 6), 1)
    foot_s = f["kpi_lbl"].render("[T] Inspect Kripke Tree   •   [E] Export model.txt", True, (110, 125, 150))
    surface.blit(foot_s, foot_s.get_rect(center=(rect.centerx, foot_y + 7)))            



