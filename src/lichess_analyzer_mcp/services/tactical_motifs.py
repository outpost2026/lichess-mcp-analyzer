"""Taktické motivy (D65): verzovaná KB metadata a deterministické Tier A predikáty.

Čisté funkce nad ``chess.Board``: žádné volání enginu, sítě ani LLM. Metadata
jsou v ``config/tactical_motifs.json``; spustitelná pravidla žijí tady a váží se
přes ``predicate_id``. Každý zásah nese svědka (figury a pole, které motiv
dokazují) a hodnoty SEE použité pro materiální tvrzení.

Role (počítané z cache na čtení, bez engine callu):
- executed: odehraný tah vytvoří motiv v pozici po tahu;
- missed: engine best move motiv vytvoří a odehraný tah ne;
- allowed: soupeřova odpověď z engine linie po odehraném tahu motiv vytvoří
  (jde o linii enginu, nikdy o skutečnou odpověď soupeře).

Motiv popisuje geometrii a materiální důsledek na desce. Není to hodnocení
kvality tahu; kvalitu nese cp_loss a classification. Viz docs/AUDIT D65.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Mapping
from functools import lru_cache
from typing import Any

import chess

KB_SCHEMA = "tactical_motifs"
KB_VERSION = "1.1"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DEFAULT_KB_PATH = os.path.join(ROOT, "config", "tactical_motifs.json")
ROLES = ("executed", "missed", "allowed")
MATERIAL_MIN_VALUE = 3
PIECE_VALUES: dict[int, int] = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}
_ATTACKER_ORDER = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING)
_ROOK_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_BISHOP_DIRECTIONS = ((1, 1), (1, -1), (-1, 1), (-1, -1))
_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
_TIERS = ("A", "B", "C")
_ENTRY_KEYS = frozenset(
    {
        "id",
        "family",
        "tier",
        "status",
        "name_cs",
        "definition_cs",
        "predicate_id",
        "roles",
        "aliases",
        "lichess_theme",
        "related_ids",
        "witness_required",
    }
)

Hit = dict[str, Any]
Predicate = Callable[[chess.Board, chess.Move], list[Hit]]


class TacticalMotifKBError(ValueError):
    """Verzovaná KB je neplatná. Konfigurace je v repu, takže selhat hlasitě."""


def validate_kb(raw: Any) -> list[str]:
    """Vrátí seznam chyb KB (prázdný seznam = platná KB)."""
    if not isinstance(raw, Mapping):
        return ["kb: expected an object"]
    errors: list[str] = []
    if raw.get("schema") != KB_SCHEMA:
        errors.append(f"schema: expected {KB_SCHEMA!r}")
    if raw.get("kb_version") != KB_VERSION:
        errors.append(f"kb_version: expected {KB_VERSION!r}")
    families = raw.get("families")
    if not isinstance(families, Mapping) or not families:
        errors.append("families: expected a non-empty object")
        families = {}
    motifs = raw.get("motifs")
    if not isinstance(motifs, list) or not motifs:
        return errors + ["motifs: expected a non-empty list"]
    ids: set[str] = set()
    alias_owner: dict[str, str] = {}
    for index, entry in enumerate(motifs):
        if not isinstance(entry, Mapping):
            errors.append(f"motifs[{index}]: expected an object")
            continue
        motif_id = entry.get("id")
        if not isinstance(motif_id, str) or not _ID_PATTERN.match(motif_id):
            errors.append(f"motifs[{index}].id: expected ASCII snake_case")
            continue
        if motif_id in ids:
            errors.append(f"{motif_id}: duplicate id")
        ids.add(motif_id)
        unknown = sorted(set(entry) - _ENTRY_KEYS)
        if unknown:
            errors.append(f"{motif_id}: unknown keys {unknown} (rules belong in services)")
        if entry.get("family") not in families:
            errors.append(f"{motif_id}.family: unknown family")
        tier = entry.get("tier")
        if tier not in _TIERS:
            errors.append(f"{motif_id}.tier: expected A, B or C")
        for field in ("name_cs", "definition_cs"):
            value = entry.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{motif_id}.{field}: expected a non-empty string")
        predicate_id = entry.get("predicate_id")
        roles = entry.get("roles")
        if not isinstance(roles, list) or not set(roles) <= set(ROLES):
            errors.append(f"{motif_id}.roles: expected a list of {list(ROLES)}")
        if tier == "A":
            if predicate_id not in _PREDICATES:
                errors.append(f"{motif_id}.predicate_id: no implemented predicate {predicate_id!r}")
            if entry.get("status") != "implemented":
                errors.append(f"{motif_id}.status: tier A must be 'implemented'")
            if not roles:
                errors.append(f"{motif_id}.roles: tier A needs at least one role")
            if not entry.get("witness_required"):
                errors.append(f"{motif_id}.witness_required: expected a non-empty list")
        elif tier in ("B", "C"):
            if predicate_id is not None:
                errors.append(f"{motif_id}.predicate_id: planned motif has no predicate")
            if entry.get("status") != "planned":
                errors.append(f"{motif_id}.status: tier {tier} must be 'planned'")
        aliases = entry.get("aliases", [])
        if not isinstance(aliases, list) or not all(isinstance(a, str) for a in aliases):
            errors.append(f"{motif_id}.aliases: expected a list of strings")
            aliases = []
        for alias in aliases:
            if alias in alias_owner and alias_owner[alias] != motif_id:
                errors.append(
                    f"{motif_id}.aliases: {alias!r} already belongs to {alias_owner[alias]}"
                )
            alias_owner[alias] = motif_id
    for alias, owner in alias_owner.items():
        if alias in ids and alias != owner:
            errors.append(f"{owner}.aliases: {alias!r} collides with a motif id")
    for entry in motifs:
        if not isinstance(entry, Mapping):
            continue
        for related in entry.get("related_ids") or []:
            if related not in ids:
                errors.append(f"{entry.get('id')}.related_ids: unknown id {related!r}")
    return errors


@lru_cache(maxsize=4)
def _load_kb_cached(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        raw = json.load(handle)
    errors = validate_kb(raw)
    if errors:
        raise TacticalMotifKBError("; ".join(errors))
    return raw


def load_kb(path: str = DEFAULT_KB_PATH) -> dict[str, Any]:
    """Načte a ověří verzovanou KB (cache podle cesty; výsledek nemutovat)."""
    return _load_kb_cached(os.path.abspath(path))


def _value(piece_type: int | None) -> int:
    if piece_type is None:
        return 0
    return PIECE_VALUES[piece_type]


def _describe(board: chess.Board, square: chess.Square) -> dict[str, Any]:
    piece = board.piece_at(square)
    if piece is None:
        return {"square": chess.square_name(square), "piece": "", "color": "", "value": 0}
    return {
        "square": chess.square_name(square),
        "piece": chess.piece_symbol(piece.piece_type).upper(),
        "color": "white" if piece.color == chess.WHITE else "black",
        "value": _value(piece.piece_type),
    }


def _after(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def _with_turn(board: chess.Board, color: chess.Color) -> chess.Board:
    if board.turn == color:
        return board
    flipped = board.copy(stack=False)
    flipped.turn = color
    return flipped


def _hit(motif: str, rule_id: str, family: str, witness: dict[str, Any]) -> Hit:
    return {"motif": motif, "rule_id": rule_id, "family": family, "witness": witness}


def _least_attacker(
    board: chess.Board, color: chess.Color, square: chess.Square, occupied: chess.Bitboard
) -> chess.Square | None:
    """Nejslabší útočník strany ``color`` na ``square`` s danou obsazenosti (x-ray přes uvolněná pole)."""
    attackers = board.attackers_mask(color, square, occupied) & occupied
    if not attackers:
        return None
    for piece_type in _ATTACKER_ORDER:
        for candidate in chess.scan_forward(attackers & board.pieces_mask(piece_type, color)):
            if _may_capture(board, color, candidate, square, occupied, piece_type):
                return candidate
    return None


def _may_capture(
    board: chess.Board,
    color: chess.Color,
    origin: chess.Square,
    target: chess.Square,
    occupied: chess.Bitboard,
    piece_type: int,
) -> bool:
    """Pinutá figura bere jen po linii pinu; král nebere do chráněného pole."""
    pin = board.pin_mask(color, origin)
    if pin != chess.BB_ALL and not (pin >> target) & 1:
        return False
    if piece_type == chess.KING:
        vacated = occupied & ~chess.BB_SQUARES[origin]
        return not (board.attackers_mask(not color, target, vacated) & vacated)
    return True


def static_exchange(board: chess.Board, move: chess.Move) -> int:
    """SEE (body) pro stranu na tahu: čistý zisk výměny na cílovém poli.

    Výměnu může kterákoli strana kdykoli ukončit. Útočníci se berou od
    nejslabšího a respektují piny (pin mimo linii cíle brání braní), x-ray přes
    uvolněná pole se počítá. Nezpracováno: promoce během výměny a změny pinů
    uprostřed výměny (zjednodušení, viz D65).
    """
    attacker = board.piece_at(move.from_square)
    if attacker is None:
        return 0
    target = move.to_square
    if board.is_en_passant(move):
        captured_square = chess.square(
            chess.square_file(target), chess.square_rank(move.from_square)
        )
        captured_value = PIECE_VALUES[chess.PAWN]
    else:
        captured_square = target
        target_piece = board.piece_at(target)
        captured_value = _value(target_piece.piece_type if target_piece is not None else None)
    occupied = (
        board.occupied & ~chess.BB_SQUARES[move.from_square] & ~chess.BB_SQUARES[captured_square]
    )
    on_square = _value(move.promotion or attacker.piece_type)
    values = [captured_value]
    side = not board.turn
    while True:
        source = _least_attacker(board, side, target, occupied)
        if source is None:
            break
        values.append(on_square)
        occupant = board.piece_at(source)
        on_square = _value(occupant.piece_type) if occupant is not None else 0
        occupied &= ~chess.BB_SQUARES[source]
        side = not side
    best = 0
    for value in reversed(values[1:]):
        best = max(0, value - best)
    return values[0] - best


def _capture(board: chess.Board, source: chess.Square, target: chess.Square) -> int | None:
    """SEE braní ``source`` x ``target`` pro ``board.turn``; None = tah není legální."""
    piece = board.piece_at(source)
    if piece is None:
        return None
    promotion = (
        chess.QUEEN
        if piece.piece_type == chess.PAWN and chess.square_rank(target) in (0, 7)
        else None
    )
    move = chess.Move(source, target, promotion=promotion)
    if not board.is_legal(move):
        return None
    return static_exchange(board, move)


def _best_capture(board: chess.Board, target: chess.Square) -> tuple[chess.Square, int] | None:
    """Nejslabší legální braní cíle stranou na tahu a jeho SEE."""
    source = _least_attacker(board, board.turn, target, board.occupied)
    if source is None:
        return None
    see = _capture(board, source, target)
    return None if see is None else (source, see)


def _wins_on(board: chess.Board, target: chess.Square) -> bool:
    best = _best_capture(board, target)
    return best is not None and best[1] > 0


def _still_wins(board: chess.Board, source: chess.Square, target: chess.Square) -> bool:
    """Figura na ``source`` stále vyhrává materiál braním ``target`` (strana na tahu)."""
    if board.color_at(source) != board.turn or board.color_at(target) != (not board.turn):
        return False
    see = _capture(board, source, target)
    return see is not None and see > 0


def _fork_survives_replies(
    after: chess.Board, forker: chess.Square, targets: list[chess.Square]
) -> bool:
    """Každá odpověď soupeře ponechá aspoň jednu vyhrávající hrozbu (vidlička je vynucená)."""
    replies = list(after.legal_moves)
    if not replies:
        return False
    for reply in replies:
        if reply.to_square == forker:
            if static_exchange(after, reply) >= 0:
                return False
            continue
        replied = _after(after, reply)
        if not any(_still_wins(replied, forker, target) for target in targets):
            return False
    return True


def _fork_v1(board: chess.Board, move: chess.Move) -> list[Hit]:
    moved = board.piece_at(move.from_square)
    if moved is None or moved.piece_type == chess.KING:
        return []
    me = board.turn
    after = _after(board, move)
    forker = move.to_square
    attacked = after.attacks_mask(forker) & after.occupied_co[not me]
    if not attacked:
        return []
    me_view = _with_turn(after, me)
    targets: list[dict[str, Any]] = []
    winning: list[chess.Square] = []
    check = False
    for square in chess.scan_forward(attacked):
        piece = after.piece_at(square)
        if piece is None:
            continue
        if piece.piece_type == chess.KING:
            check = True
            targets.append({**_describe(after, square), "kind": "check", "see": None})
            continue
        see = _capture(me_view, forker, square)
        threat = see is not None and see > 0 and _value(piece.piece_type) >= MATERIAL_MIN_VALUE
        if threat:
            winning.append(square)
        targets.append(
            {**_describe(after, square), "kind": "threat" if threat else "attacked", "see": see}
        )
    if len(winning) < 2 and not (check and winning):
        return []
    if not _fork_survives_replies(after, forker, winning):
        return []
    witness = {"attacker": _describe(after, forker), "targets": targets, "check": check}
    return [_hit("fork", "fork_v1", "double_attack", witness)]


def _ray_pair(
    board: chess.Board, origin: chess.Square, file_step: int, rank_step: int
) -> tuple[chess.Square, chess.Square] | None:
    """První dvě obsazená pole na paprsku od ``origin`` (x-ray: druhé je za prvním)."""
    file = chess.square_file(origin) + file_step
    rank = chess.square_rank(origin) + rank_step
    first: chess.Square | None = None
    while 0 <= file < 8 and 0 <= rank < 8:
        square = chess.square(file, rank)
        if board.piece_at(square) is not None:
            if first is None:
                first = square
            else:
                return first, square
        file += file_step
        rank += rank_step
    return None


def _line_patterns(board: chess.Board, color: chess.Color) -> set[tuple[int, int, int]]:
    """Trojice (slider, přední figura, zadní figura) soupeře na jedné lince slideru ``color``."""
    patterns: set[tuple[int, int, int]] = set()
    sliders = (
        board.pieces_mask(chess.BISHOP, color)
        | board.pieces_mask(chess.ROOK, color)
        | board.pieces_mask(chess.QUEEN, color)
    )
    for slider in chess.scan_forward(sliders):
        piece = board.piece_at(slider)
        if piece is None:
            continue
        directions: list[tuple[int, int]] = []
        if piece.piece_type in (chess.BISHOP, chess.QUEEN):
            directions.extend(_BISHOP_DIRECTIONS)
        if piece.piece_type in (chess.ROOK, chess.QUEEN):
            directions.extend(_ROOK_DIRECTIONS)
        for file_step, rank_step in directions:
            pair = _ray_pair(board, slider, file_step, rank_step)
            if pair is None:
                continue
            front, back = pair
            if board.color_at(front) == (not color) and board.color_at(back) == (not color):
                patterns.add((slider, front, back))
    return patterns


def _line_survives(
    replied: chess.Board,
    reply: chess.Move,
    slider: chess.Square,
    front: chess.Square,
    back: chess.Square | None,
) -> bool:
    """Po odpovědi zůstane braní cíle (i na novém poli) nebo zadní figury přes slider."""
    if reply.from_square == front and _wins_on(replied, reply.to_square):
        return True
    if reply.from_square != front and _wins_on(replied, front):
        return True
    return back is not None and _still_wins(replied, slider, back)


def _line_front_replies(
    after: chess.Board,
    slider: chess.Square,
    front: chess.Square,
    back: chess.Square | None,
) -> int | None:
    """Line check: sliding piece cannot be captured for free and the front piece cannot escape."""
    replies = list(after.legal_moves)
    if not replies:
        return None
    checked = 0
    for reply in replies:
        if reply.to_square == slider:
            if static_exchange(after, reply) >= 0:
                return None
            continue
        if reply.from_square != front:
            continue
        checked += 1
        if not _line_survives(_after(after, reply), reply, slider, front, back):
            return None
    return checked


def _line_hits(board: chess.Board, move: chess.Move) -> list[Hit]:
    me = board.turn
    after = _after(board, move)
    created = _line_patterns(after, me) - _line_patterns(board, me)
    hits: list[Hit] = []
    for slider, front, back in sorted(created):
        front_piece = after.piece_at(front)
        back_piece = after.piece_at(back)
        if front_piece is None or back_piece is None or front_piece.piece_type == chess.KING:
            continue
        if back_piece.piece_type == chess.KING:
            motif, subtype, behind = "pin", "absolute", None
        else:
            front_value = _value(front_piece.piece_type)
            back_value = _value(back_piece.piece_type)
            if back_value < MATERIAL_MIN_VALUE:
                continue
            if back_value > front_value:
                motif, subtype = "pin", "relative"
            elif front_value > back_value:
                motif, subtype = "skewer", "value"
            else:
                continue
            behind = back
        threat = _best_capture(_with_turn(after, me), front)
        if threat is None or threat[1] <= 0:
            continue
        checked = _line_front_replies(after, slider, front, behind)
        if checked is None:
            continue
        attacker, see = threat
        witness = {
            "slider": _describe(after, slider),
            "front": _describe(after, front),
            "back": _describe(after, back),
            "subtype": subtype,
            "threat": {
                "attacker": _describe(after, attacker),
                "target": chess.square_name(front),
                "see": see,
            },
            "checked_replies": checked,
        }
        rule_id = "pin_v1" if motif == "pin" else "skewer_v1"
        hits.append(_hit(motif, rule_id, "line", witness))
    return hits


def _pin_v1(board: chess.Board, move: chess.Move) -> list[Hit]:
    return [hit for hit in _line_hits(board, move) if hit["motif"] == "pin"]


def _skewer_v1(board: chess.Board, move: chess.Move) -> list[Hit]:
    return [hit for hit in _line_hits(board, move) if hit["motif"] == "skewer"]


def _opponent_can_win_attacker(after: chess.Board, attacker: chess.Square, me: chess.Color) -> bool:
    """True when the side to move can capture ``attacker`` with SEE >= 0.

    A threat-based motif is not a real threat when the opponent simply takes
    the attacking piece (e.g. M5CINItO 13...Nxf2 Kxf2). Fork/line motifs check
    the same safety inside their reply loops; threat motifs ask this once.
    """
    if after.turn == me:
        after = _with_turn(after, not me)
    occupied = after.occupied
    for source in chess.scan_forward(after.attackers_mask(not me, attacker, occupied) & occupied):
        see = _capture(after, source, attacker)
        if see is not None and see >= 0:
            return True
    return False


def _discovery_hits(board: chess.Board, move: chess.Move) -> list[Hit]:
    """Odkryté útoky: tah uvolnil linii vlastního slideru na soupeřovu figuru."""
    me = board.turn
    opp = not me
    origin = chess.BB_SQUARES[move.from_square]
    after = _after(board, move)
    sliders = (
        after.pieces_mask(chess.BISHOP, me)
        | after.pieces_mask(chess.ROOK, me)
        | after.pieces_mask(chess.QUEEN, me)
    ) & ~chess.BB_SQUARES[move.to_square]
    moved = {
        "from": chess.square_name(move.from_square),
        "to": chess.square_name(move.to_square),
        "piece": chess.piece_symbol(_piece_type_at(board, move.from_square)).upper(),
    }
    me_view: chess.Board | None = None
    hits: list[Hit] = []
    for slider in chess.scan_forward(sliders):
        before_attacks = board.attacks_mask(slider) & board.occupied_co[opp]
        after_attacks = after.attacks_mask(slider) & after.occupied_co[opp]
        slider_safe: bool | None = None
        for target in chess.scan_forward(after_attacks & ~before_attacks):
            if not chess.between(slider, target) & origin:
                continue
            piece = after.piece_at(target)
            if piece is None:
                continue
            if piece.piece_type == chess.KING:
                check_witness: dict[str, Any] = {
                    "slider": _describe(after, slider),
                    "target": _describe(after, target),
                    "moved": moved,
                }
                hits.append(
                    _hit("discovered_check", "discovered_check_v1", "discovery", check_witness)
                )
                continue
            if _value(piece.piece_type) < MATERIAL_MIN_VALUE:
                continue
            if slider_safe is None:
                slider_safe = not _opponent_can_win_attacker(after, slider, me)
            if not slider_safe:
                continue
            if me_view is None:
                me_view = _with_turn(after, me)
            see = _capture(me_view, slider, target)
            if see is None or see <= 0:
                continue
            attack_witness: dict[str, Any] = {
                "slider": _describe(after, slider),
                "target": _describe(after, target),
                "moved": moved,
                "see": see,
            }
            hits.append(
                _hit("discovered_attack", "discovered_attack_v2", "discovery", attack_witness)
            )
    return hits


def _piece_type_at(board: chess.Board, square: chess.Square) -> int:
    piece = board.piece_at(square)
    return piece.piece_type if piece is not None else chess.PAWN


def _discovered_attack_v2(board: chess.Board, move: chess.Move) -> list[Hit]:
    return [hit for hit in _discovery_hits(board, move) if hit["motif"] == "discovered_attack"]


def _discovered_check_v1(board: chess.Board, move: chess.Move) -> list[Hit]:
    return [hit for hit in _discovery_hits(board, move) if hit["motif"] == "discovered_check"]


def _double_check_v1(board: chess.Board, move: chess.Move) -> list[Hit]:
    if not board.gives_check(move):
        return []
    after = _after(board, move)
    checkers = list(after.checkers())
    if len(checkers) < 2:
        return []
    witness = {
        "checkers": [_describe(after, square) for square in checkers],
        "moved_is_checker": move.to_square in checkers,
    }
    return [_hit("double_check", "double_check_v1", "discovery", witness)]


def _hanging_map(board: chess.Board) -> dict[chess.Square, tuple[chess.Square, int]]:
    """Soupeřovy figury (hodnoty >= 3) s kladným SEE braním pro stranu na tahu."""
    result: dict[chess.Square, tuple[chess.Square, int]] = {}
    targets = board.occupied_co[not board.turn] & ~board.kings & ~board.pawns
    for target in chess.scan_forward(targets):
        piece = board.piece_at(target)
        if piece is None or _value(piece.piece_type) < MATERIAL_MIN_VALUE:
            continue
        best = _best_capture(board, target)
        if best is not None and best[1] > 0:
            result[target] = best
    return result


def _hanging_v2(board: chess.Board, move: chess.Move) -> list[Hit]:
    me = board.turn
    before = _hanging_map(board)
    real_after = _after(board, move)
    after = _with_turn(real_after, me)
    after_map = _hanging_map(after)
    hits: list[Hit] = []
    safe_cache: dict[chess.Square, bool] = {}
    for target in sorted(after_map):
        if target in before:
            continue
        attacker, see = after_map[target]
        if attacker not in safe_cache:
            safe_cache[attacker] = not _opponent_can_win_attacker(real_after, attacker, me)
        if not safe_cache[attacker]:
            continue
        witness = {
            "target": _describe(after, target),
            "attacker": _describe(after, attacker),
            "see": see,
            "defenders": len(chess.SquareSet(after.attackers_mask(not me, target, after.occupied))),
        }
        hits.append(_hit("hanging_piece", "hanging_piece_v2", "hanging", witness))
    return hits


def _back_rank_mate_v1(board: chess.Board, move: chess.Move) -> list[Hit]:
    """Terminální mat, král na vlastní základní řadě uzavřený vlastními figurami."""
    if not board.gives_check(move):
        return []
    after = _after(board, move)
    if not after.is_checkmate():
        return []
    mated = after.turn
    king = after.king(mated)
    if king is None:
        return []
    home = chess.BB_RANK_1 if mated == chess.WHITE else chess.BB_RANK_8
    if not chess.BB_SQUARES[king] & home:
        return []
    off_rank = chess.BB_KING_ATTACKS[king] & ~home
    if not off_rank or off_rank & ~after.occupied_co[mated]:
        return []
    witness = {
        "king": _describe(after, king),
        "own_blockers": len(chess.SquareSet(off_rank)),
        "checkers": [_describe(after, square) for square in after.checkers()],
        "mate_move": move.uci(),
    }
    return [_hit("back_rank_mate", "back_rank_mate_v1", "mate", witness)]


_PREDICATES: dict[str, Predicate] = {
    "fork_v1": _fork_v1,
    "pin_v1": _pin_v1,
    "skewer_v1": _skewer_v1,
    "discovered_attack_v2": _discovered_attack_v2,
    "discovered_check_v1": _discovered_check_v1,
    "double_check_v1": _double_check_v1,
    "hanging_piece_v2": _hanging_v2,
    "back_rank_mate_v1": _back_rank_mate_v1,
}


def implemented_predicate_ids() -> tuple[str, ...]:
    return tuple(_PREDICATES)


def motifs_after_move(board: chess.Board, move: chess.Move) -> list[Hit]:
    """Tier A zásahy, které tah ``move`` vytvoří (``board`` je pozice před tahem)."""
    hits: list[Hit] = []
    for predicate in _PREDICATES.values():
        hits.extend(predicate(board, move))
    return hits


def _board_from_fen(fen: str) -> chess.Board | None:
    if not fen:
        return None
    try:
        board = chess.Board(fen)
    except ValueError:
        return None
    return board if board.is_valid() else None


def _legal_move(board: chess.Board, uci: str) -> chess.Move | None:
    if not uci:
        return None
    try:
        move = chess.Move.from_uci(uci)
    except ValueError:
        return None
    return move if board.is_legal(move) else None


def _parse_san(board: chess.Board, san: str) -> chess.Move | None:
    try:
        return board.parse_san(san)
    except ValueError:
        return None


def _engine_reply(
    board: chess.Board, played: chess.Move, engine_lines: Any
) -> tuple[chess.Move | None, str | None]:
    """Odpověď soupeře z engine linie, jejíž první tah je odehraný tah (PV sekvenčně, GT-075)."""
    if not isinstance(engine_lines, list) or not engine_lines:
        return None, "no_engine_lines"
    for line in engine_lines:
        if not isinstance(line, Mapping):
            continue
        pv = line.get("pv")
        if not isinstance(pv, list) or not pv:
            continue
        if _parse_san(board, str(pv[0])) != played:
            continue
        if len(pv) < 2:
            return None, "no_reply_in_line"
        reply = _parse_san(_after(board, played), str(pv[1]))
        if reply is None:
            return None, "reply_unparseable"
        return reply, None
    return None, "no_engine_line_for_played"


def _public(hit: Hit, role: str, basis: str) -> dict[str, Any]:
    return {
        "motif": hit["motif"],
        "role": role,
        "family": hit["family"],
        "rule_id": hit["rule_id"],
        "kb_version": KB_VERSION,
        "tier": "A",
        "basis": basis,
        "witness": hit["witness"],
    }


def tactical_motifs_for_move(move: Mapping[str, Any]) -> dict[str, Any]:
    """Role motivů pro jeden tah z cache (bez engine callu).

    ``move`` je dict z ``analysis["moves"]`` (fen = pozice před tahem, move_uci,
    best_move_uci, engine_lines[].pv v SAN). Chybějící důkaz je explicitní
    ``unavailable`` důvod, ne tichý výpadek.
    """
    result: dict[str, Any] = {
        "kb_version": KB_VERSION,
        "executed": [],
        "missed": [],
        "allowed": [],
        "unavailable": {},
    }
    board = _board_from_fen(str(move.get("fen") or ""))
    if board is None:
        result["unavailable"] = {"all": "no_valid_fen"}
        return result
    played = _legal_move(board, str(move.get("move_uci") or ""))
    if played is None:
        result["unavailable"] = {"all": "illegal_or_missing_move"}
        return result
    executed = motifs_after_move(board, played)
    result["executed"] = [_public(hit, "executed", "played_move") for hit in executed]
    executed_ids = {hit["motif"] for hit in executed}
    best_uci = str(move.get("best_move_uci") or "")
    if not best_uci:
        result["unavailable"]["missed"] = "no_best_move"
    elif best_uci == move.get("move_uci"):
        result["unavailable"]["missed"] = "played_is_best"
    else:
        best = _legal_move(board, best_uci)
        if best is None:
            result["unavailable"]["missed"] = "illegal_best_move"
        else:
            missed = [
                hit for hit in motifs_after_move(board, best) if hit["motif"] not in executed_ids
            ]
            result["missed"] = [_public(hit, "missed", "best_move_uci") for hit in missed]
    reply, reason = _engine_reply(board, played, move.get("engine_lines"))
    if reply is None:
        result["unavailable"]["allowed"] = reason or "no_reply"
    else:
        allowed = motifs_after_move(_after(board, played), reply)
        result["allowed"] = [_public(hit, "allowed", "engine_line_reply") for hit in allowed]
    return result
