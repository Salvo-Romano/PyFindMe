import os
import pygame

ACTION_NAMES = {
    "ATTACK": "Atk", "DEFEND": "Def", "COUNTER": "Brk", "BUFF": "Buf", "SPECIAL": "Spc"
}

_TV_FONTS = {}

def _get_tv_fonts():
    if not _TV_FONTS:
        base_dir = os.path.dirname(os.path.abspath(__file__))

        def load_cp(filename, size, bold=True):
            path = os.path.join(base_dir, "fonts", filename)
            if os.path.exists(path):
                return pygame.font.Font(path, size)
            return pygame.font.SysFont("bahnschrift", size, bold=bold)

        _TV_FONTS["header"] = load_cp("ChakraPetch-Bold.ttf", 20, bold=True)
        _TV_FONTS["section"] = load_cp("ChakraPetch-SemiBold.ttf", 12, bold=True)
        _TV_FONTS["body"] = load_cp("ChakraPetch-Medium.ttf", 13, bold=False)
        _TV_FONTS["kpi_val"] = pygame.font.SysFont("consolas", 16, bold=True)
        _TV_FONTS["kpi_lbl"] = load_cp("ChakraPetch-Medium.ttf", 11, bold=False)
        _TV_FONTS["mono"] = pygame.font.SysFont("consolas", 13, bold=True)
        _TV_FONTS["mono_sm"] = pygame.font.SysFont("consolas", 12)
    return _TV_FONTS


def _draw_card(surface, rect, accent_color=None, bg=(22, 21, 29), border=(52, 50, 66)):
    pygame.draw.rect(surface, bg, rect, border_radius=2)
    pygame.draw.rect(surface, border, rect, width=1, border_radius=2)
    if accent_color:
        accent_rect = pygame.Rect(rect.x, rect.y + 4, 3, rect.height - 8)
        pygame.draw.rect(surface, accent_color, accent_rect)


class TreeViewer:
    def __init__(self):
        self.selected_node = None
        self._last_root = None
        self.scroll_y = 0
        self.clickable_rects = []

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 4:  # Wheel up
                self.scroll_y = min(0, self.scroll_y + 40)
            elif event.button == 5:  # Wheel down
                self.scroll_y -= 40
            elif event.button == 1:
                for rect, node in self.clickable_rects:
                    if rect.collidepoint(event.pos):
                        self.selected_node = node
                        break

    def draw(self, surface, root_node, font_title, font_body, screen_w, screen_h):
        f = _get_tv_fonts()

        # Sfondo coerente con FINDME ENGINE
        overlay = pygame.Surface((screen_w, screen_h), pygame.SRCALPHA)
        overlay.fill((16, 15, 20, 245))
        surface.blit(overlay, (0, 0))

        # Header allineato ai 62px del pannello laterale
        header_h = 62
        pygame.draw.rect(surface, (20, 19, 27), (0, 0, screen_w, header_h))
        pygame.draw.line(surface, (225, 175, 70), (0, header_h), (screen_w, header_h), 1)

        surface.blit(f["header"].render("KRIPKE HORIZON INSPECTOR", True, (240, 244, 252)), (20, 11))
        surface.blit(f["kpi_lbl"].render("CGS State-Space Explorer", True, (135, 150, 175)), (20, 37))

        hint_s = f["kpi_lbl"].render("Scroll: navigate   •   Click: inspect node   •   [T] Close", True, (135, 150, 175))
        surface.blit(hint_s, (screen_w - hint_s.get_width() - 20, 24))

        if not root_node:
            return

        # Reset automatico della selezione quando cambia turno/albero
        if root_node is not self._last_root:
            self._last_root = root_node
            self.selected_node = root_node
            self.scroll_y = 0

        if not self.selected_node:
            self.selected_node = root_node

        self.clickable_rects = []

        # Layout responsivo: 3 colonne nell'area sinistra, ispettore a destra
        pad = 16
        panel_w = max(280, int(screen_w * 0.30))
        tree_w = screen_w - panel_w - (pad * 3)
        clip_rect = pygame.Rect(pad, header_h + 12, tree_w, screen_h - header_h - 24)
        surface.set_clip(clip_rect)

        gap = 24
        col_w = max(160, (tree_w - (gap * 2) - 12) // 3)
        x_depths = [pad + 4, pad + 4 + col_w + gap, pad + 4 + (col_w + gap) * 2]

        y_cursor = header_h + 20 + self.scroll_y
        node_h = 52

        # Radice (t)
        root_rect = pygame.Rect(x_depths[0], y_cursor, col_w, node_h)
        self._draw_node(surface, root_rect, root_node, "Root (t0)", f, is_selected=(self.selected_node == root_node), is_root=True)
        self.clickable_rects.append((root_rect, root_node))

        # Livelli 1 e 2
        l1_y = y_cursor
        for ap_1, an_1, prob_1, child_1 in root_node.transitions:
            c1_rect = pygame.Rect(x_depths[1], l1_y, col_w, node_h)
            lbl_1 = f"[{ACTION_NAMES.get(ap_1.name, '?')},{ACTION_NAMES.get(an_1.name, '?')}] {prob_1*100:.0f}%"

            pygame.draw.line(surface, (55, 70, 95), (root_rect.right, root_rect.centery), (c1_rect.left, c1_rect.centery), 1)
            self._draw_node(surface, c1_rect, child_1, lbl_1, f, is_selected=(self.selected_node == child_1))
            self.clickable_rects.append((c1_rect, child_1))

            l2_y = l1_y
            for ap_2, an_2, prob_2, child_2 in child_1.transitions[:3]:
                c2_rect = pygame.Rect(x_depths[2], l2_y, col_w, node_h)
                lbl_2 = f"[{ACTION_NAMES.get(ap_2.name, '?')},{ACTION_NAMES.get(an_2.name, '?')}] {prob_2*100:.0f}%"

                pygame.draw.line(surface, (42, 54, 76), (c1_rect.right, c1_rect.centery), (c2_rect.left, c2_rect.centery), 1)
                self._draw_node(surface, c2_rect, child_2, lbl_2, f, is_selected=(self.selected_node == child_2))
                self.clickable_rects.append((c2_rect, child_2))
                l2_y += node_h + 8

            l1_y = max(l1_y + node_h + 14, l2_y + 8)

        surface.set_clip(None)

        # Pannello Ispettore a destra
        panel_x = (pad * 2) + tree_w
        panel_rect = pygame.Rect(panel_x, header_h + 12, panel_w, screen_h - header_h - 24)
        self._draw_inspector(surface, panel_rect, self.selected_node, f)

    def _draw_node(self, surface, rect, node, label, f, is_selected=False, is_root=False):
        bg = (28, 36, 54) if is_selected else (20, 24, 34)
        border = (245, 200, 75) if is_selected else (45, 56, 78)

        accent = (75, 195, 245) if is_root else (85, 105, 140)
        if "Dead_N" in node.atomic_props:
            accent = (220, 75, 75)
        elif "Dead_P" in node.atomic_props:
            accent = (70, 215, 135)
        if is_selected:
            accent = (245, 200, 75)

        _draw_card(surface, rect, accent_color=accent, bg=bg, border=border)

        lbl_col = (140, 232, 255) if is_root else (245, 205, 90)
        surface.blit(f["mono"].render(label, True, lbl_col), (rect.x + 10, rect.y + 8))

        p, n = node.state.player, node.state.npc
        st_str = f"P:{p.hp}/{p.sp}sp  N:{n.hp}/{n.sp}sp"
        surface.blit(f["mono_sm"].render(st_str, True, (180, 192, 212)), (rect.x + 10, rect.y + 28))

    def _draw_mini_bar(self, surface, x, y, w, val, max_val, col):
        pygame.draw.rect(surface, (28, 34, 48), (x, y, w, 7), border_radius=3)
        ratio = max(0.0, min(1.0, val / max_val)) if max_val > 0 else 0
        if ratio > 0:
            pygame.draw.rect(surface, col, (x, y, max(4, int(w * ratio)), 7), border_radius=3)

    def _draw_inspector(self, surface, rect, node, f):
        pygame.draw.rect(surface, (20, 19, 27), rect, border_radius=10)
        pygame.draw.rect(surface, (55, 52, 68), rect, width=1, border_radius=2)

        px = rect.x + 16
        pw = rect.width - 32
        y = rect.y + 16

        surface.blit(f["section"].render("STATE DETAILS", True, (120, 140, 170)), (px, y))
        y += 22

        # Griglia 3 mini-KPI
        gap = 8
        tw = (pw - gap * 2) // 3
        kpis = [
            (f"D{node.depth}", "DEPTH", (140, 210, 255)),
            (f"{node.prob * 100:.0f}%", "PROB", (245, 200, 75)),
            (f"{len(node.transitions)}", "OUT", (85, 215, 145)),
        ]
        for idx, (val, lbl, col) in enumerate(kpis):
            tx = px + idx * (tw + gap)
            _draw_card(surface, pygame.Rect(tx, y, tw, 44))
            surface.blit(f["kpi_val"].render(val, True, col), (tx + 10, y + 6))
            surface.blit(f["kpi_lbl"].render(lbl, True, (125, 140, 165)), (tx + 10, y + 25))
        y += 58

        # Card Player e NPC
        p, n = node.state.player, node.state.npc
        fighters = [
            (f"PLAYER [{p.char_class}]", p, (75, 180, 245)),
            (f"NPC [{n.char_class}]", n, (230, 85, 85)),
        ]
        for title, ch, accent in fighters:
            card = pygame.Rect(px, y, pw, 62)
            _draw_card(surface, card, accent_color=accent)
            surface.blit(f["section"].render(title, True, accent), (px + 12, y + 7))

            hp_s = f["mono_sm"].render(f"HP {max(0, ch.hp)}/{ch.stats['max_hp']}  |  SP {ch.sp}/{ch.stats['sp_threshold']}", True, (205, 215, 230))
            surface.blit(hp_s, (px + 12, y + 25))
            self._draw_mini_bar(surface, px + 12, y + 45, pw - 24, ch.hp, ch.stats["max_hp"], (70, 205, 130))
            y += 72

        # Atomic Propositions con pill-tag che vanno a capo (zero overflow)
        y += 4
        surface.blit(f["section"].render("ATOMIC PROPOSITIONS", True, (120, 140, 170)), (px, y))
        y += 22

        cx, cy = px, y
        props = sorted(node.atomic_props) if node.atomic_props else ["None"]
        for prop in props:
            tag_w = f["mono_sm"].size(prop)[0] + 16
            if cx + tag_w > rect.right - 16:
                cx = px
                cy += 24
            if cy > rect.bottom - 28:
                break
            tag_rect = pygame.Rect(cx, cy, tag_w, 20)
            pygame.draw.rect(surface, (28, 27, 38), tag_rect, border_radius=10)
            pygame.draw.rect(surface, (68, 65, 85), tag_rect, width=1, border_radius=2)
            surface.blit(f["mono_sm"].render(prop, True, (185, 205, 232)), (cx + 8, cy + 3))
            cx += tag_w + 6