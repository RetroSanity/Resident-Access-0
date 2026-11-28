"""The Water Pool's crate puzzle (pl0d): three wooden crates and a silver one in the pit, and a
railing that turns about the post in the middle of the pit from Rebecca's water controls up on
the left. The wooden crates have to end up in a row along the far (south) wall, so that when the
pit is filled they float up as a bridge to the Handle; the silver one sinks, and goes in the top
right corner out of the way.

What the mod knows (from driving it): the pit is three crates wide (x about 600, 700, 800 cm) and
the crates start at the back wall (the north, z 150): one by the ladder (600), one in the middle
(700), the silver one in front of the middle one (700, 250), and one already at the far wall
(700, 545). The railing is one straight bar about 2.5 m long through the post at (700, 349); it
either runs across the pit (left to right: nothing gets from the back half to the front half) or
along it (front to back, down the middle: the left and right lanes are open). Each turn is a
quarter turn, so two turns the same way bring it back. Crates slide for as long as they are
pushed. A narrow gap runs along the back wall behind the crates, from the ladder's foot."""
import logging
import math
import struct
import time

from . import room as R

MM = 10.0
ROOM = "pl0d"
POST = (700.0, 349.0)
BAR_HALF = 127.0
START = {"by the ladder": (600.0, 150.0), "middle": (700.0, 150.0), "far": (700.0, 545.0)}
CONTROLS = (467.0, 309.0)
LADDER_FOOT = (570.0, 55.0)

TURN = ("Rebecca turns the railing: at the water controls up on the left, choose Turn the railing "
        "right. ")


class PoolMixin:
    def pool_here(self):
        rd = self.room_data
        return bool(rd) and rd.base_code == ROOM

    def pool_objs(self):
        """{"silver": (x, z), "by the ladder": ..., "middle": ..., "far": ..., "along": bool} in
        cm, or None. The wooden crates are told apart by where they were first seen in the room
        (or, seen first part way through, by where they are)."""
        if not self.pool_here():
            return None
        try:
            objs = self.push_objs()
        except Exception:
            return None
        crates, gate = [], None
        for a, p in objs:
            if p[1] > -100.0:
                gate = a
            else:
                try:
                    r = struct.unpack("<f", self.mem.read(a + 0x18C, 4))[0]
                except Exception:
                    r = 126.0
                crates.append((a, (p[0], p[2]), r < 125.0))
        if gate is None or len(crates) != 4:
            return None
        out = {}
        silver = [c for c in crates if c[2]]
        wood = [c for c in crates if not c[2]]
        if len(silver) != 1:
            return None
        out["silver"] = silver[0][1]
        names = getattr(self, "pool_names", None)
        if not names or names[0] != self.scene or set(names[1]) != {a for a, _p, _s in wood}:
            names = (self.scene, self.pool_name_wood(wood))
            self.pool_names = names
        for a, p, _s in wood:
            out[names[1][a]] = p
        try:
            qx, qy, qz, qw = struct.unpack("<4f", self.mem.read(gate + 0x50, 16))
            yaw = 2.0 * math.atan2(qy, qw)
        except Exception:
            return None
        out["along"] = abs(math.cos(yaw)) < 0.7
        return out

    @staticmethod
    def pool_name_wood(wood):
        """{address: name} for the three wooden crates."""
        names = {}
        left = list(wood)
        at_start = all(min(math.hypot(p[0] - sx, p[1] - sz) for sx, sz in START.values()) < 30.0
                       for _a, p, _s in wood)
        if at_start:
            for a, p, _s in wood:
                names[a] = min(START, key=lambda k: math.hypot(p[0] - START[k][0], p[1] - START[k][1]))
            return names
        # (part way: the far one never moves; the one by the ladder only goes down the left lane)
        far = [c for c in left if abs(c[1][0] - 700.0) < 30.0 and c[1][1] > 500.0]
        if far:
            names[far[0][0]] = "far"
            left.remove(far[0])
        lad = [c for c in left if c[1][0] < 650.0]
        if lad:
            names[lad[0][0]] = "by the ladder"
            left.remove(lad[0])
        for c, nm in zip(left, [n for n in ("by the ladder", "middle", "far") if n not in names.values()]):
            names[c[0]] = nm
        return names

    def pool_step(self):
        """(number, words, spot (x, z) cm or None, way to face or None, who) for what to do next."""
        o = self.pool_objs()
        if o is None:
            return None
        sx, sz = o["silver"]
        lx, lz = o["by the ladder"]
        mx, mz = o["middle"]
        fx, fz = o["far"]
        along = o["along"]
        east = sx >= 790.0
        off = (0, "The crates are not where the guide expects them. Leave the room and come back "
                  "to put the crates and the railing back, then start again from step 1.", None, None, None)
        if abs(fx - 700.0) > 30.0 or fz < 500.0:
            return off
        if lz >= 500.0 and mz >= 500.0:
            return (9, "Done: the three wooden crates are along the far wall. Billy climbs the ladder "
                       "out of the pit, then Rebecca chooses Fill or drain the water at the controls. "
                       "The crates float up as a bridge along the far wall: cross it from the left and "
                       "turn left for the Handle.", None, None, "Rebecca")
        if lz < 200.0 and abs(mx - 700.0) < 15.0 and mz < 200.0:
            # (the wooden crates not touched yet: the silver crate first)
            if 200.0 <= sz <= 300.0 and not east:
                if along:
                    return (1, "The railing has been turned too early. " + TURN.replace("right", "left") +
                            "once, to put it back across the pit.", None, None, "Rebecca")
                return (1, "Step 1 of 8. Billy pushes the silver crate right, east, until it stops "
                           "against the wall. Push it from its left side. To get there: down the ladder, "
                           "along the gap behind the crates to its right-hand end, down the right lane "
                           "to beside the silver crate, climb onto it from the right (hold forward and "
                           "press A), walk across it and get down off its left side.",
                        (sx - 85.0, sz), math.pi / 2, "Billy")
            if 200.0 <= sz <= 300.0 and east:
                if not along:
                    return (2, "Step 2 of 8. " + TURN + "First Billy climbs onto the silver crate, "
                               "from its left side, to be out of the railing's way.",
                            (sx - 85.0, sz), math.pi / 2, "Rebecca")
                return (3, "Step 3 of 8. Billy gets down off the front of the silver crate, the side "
                           "towards the far wall, then pushes it back, north, against the back wall.",
                        (sx, sz + 85.0), math.pi, "Billy")
            if east and 60.0 <= sz < 200.0:
                if not along:
                    return (3, "The railing has been turned again. " + TURN + "once more.",
                            None, None, "Rebecca")
                if sz > 125.0:
                    return (3, "Step 3 of 8. Keep pushing the silver crate north, against the back "
                               "wall.", (sx, sz + 85.0), math.pi, "Billy")
                return (4, "Step 4 of 8. Billy pushes the ladder crate, the wooden one by the ladder, "
                           "south, towards the far wall, until it stops beside the crate already there. Push it from "
                           "the gap along the back wall: from beside the silver crate, climb onto the "
                           "middle crate from the right, walk onto the ladder crate, get "
                           "down off its back into the gap, and turn round to face the far wall.",
                        (lx, lz - 85.0), 0.0, "Billy")
            return off
        if sz > 200.0 or not east:
            return off
        if lz < 500.0:
            if abs(lx - 600.0) > 20.0:
                return off
            if not along:
                return (4, "The railing has been turned too early. " + TURN.replace("right", "left") +
                        "once, to put it back down the middle.", None, None, "Rebecca")
            return (4, "Step 4 of 8. Keep pushing the ladder crate south, until it stops beside the "
                       "far crate.", (lx, lz - 85.0), 0.0, "Billy")
        # (the crate by the ladder is at the far wall: the middle one next)
        if mx < 790.0 and mz < 265.0 and abs(mx - 700.0) < 15.0:
            if along:
                return (5, "Step 5 of 8. " + TURN + "Billy waits in the gap along the back wall, out "
                           "of its way.", LADDER_FOOT, None, "Rebecca")
            return (6, "Step 6 of 8. Billy pushes the middle crate south, from the gap along "
                       "the back wall, until it stops against the railing.",
                    (mx, mz - 85.0), 0.0, "Billy")
        if mx < 790.0 and mz >= 265.0:
            if along:
                return off
            return (6, "Step 6 of 8. Now push the middle crate right, east, until it stops against the "
                       "wall. Push it from its left side.", (mx - 85.0, mz), math.pi / 2, "Billy")
        if mx >= 790.0 and mz < 500.0:
            if not along:
                return (7, "Step 7 of 8. " + TURN + "First Billy goes back to the gap along the back "
                           "wall, away from the railing.", LADDER_FOOT, None, "Rebecca")
            return (8, "Step 8 of 8. Billy pushes the middle crate, now by the right wall, south to "
                       "the far wall, beside the other two. Push it from its back, between it and the silver crate.",
                    (mx, mz - 85.0), 0.0, "Billy")
        return off

    def pool_thing(self):
        """The puzzle in the Puzzles list: "Crate puzzle", at the place to stand for the next push
        (or the next crate to push), facing the way to push."""
        st = self.pool_step()
        if st is None:
            return None
        n, words, spot, face, who = st
        if spot is None:
            o = self.pool_objs() or {}
            x, z = o.get("silver", (700.0, 250.0))
            if who == "Rebecca":
                x, z = CONTROLS
            y = 75.0 if who == "Rebecca" and spot is None else -300.0
        else:
            x, z = spot
            y = -300.0
        r = 15.0
        t = R.Thing("check", "Crate puzzle", (x, y, z), ((x - r, y - 10.0, z - r), (x + r, y + 10.0, z + r)),
                    puzzle=True, stand=True,
                    outline=[(x - r, z - r), (x + r, z - r), (x + r, z + r), (x - r, z + r)])
        t.pool = True
        if face is not None:
            t.face = face
            t.arrive_words = ("Here, facing the silver crate. Hold forward and press A to climb onto it."
                              if n == 2 else "Here, facing the crate. Hold forward to push it.")
        return t

    CRATE_NAMES = (("silver", "Silver crate"), ("by the ladder", "Ladder crate"),
                   ("middle", "Middle crate"), ("far", "Far crate"))
    STEP_CRATE = {1: "silver", 2: "silver", 3: "silver", 4: "by the ladder", 6: "middle", 8: "middle"}

    def pool_crates(self):
        """The four crates as things in the Puzzles list (where each one is now), the one to push
        next first."""
        o = self.pool_objs()
        if not o:
            return []
        st = self.pool_step()
        nxt = self.STEP_CRATE.get(st[0]) if st else None
        out = []
        for key, name in self.CRATE_NAMES:
            x, z = o[key]
            t = R.Thing("check", name, (x, -300.0, z), ((x - 50.0, -300.0, z - 50.0), (x + 50.0, -200.0, z + 50.0)),
                        puzzle=True)
            t.pool_crate = key
            t.pool_next = key == nxt
            out.append(t)
        out.sort(key=lambda t: not t.pool_next)
        return out

    def pool_words(self, t=None):
        st = self.pool_step()
        return st[1] if st else ""

    def pool_extra(self):
        """Circles (x, y, z mm, radius) for auto walk to keep clear of: the crates and the
        railing (neither is in the room's own walls)."""
        o = self.pool_objs()
        if not o:
            return ()
        out = []
        y = -3000.0
        for k in ("silver", "by the ladder", "middle", "far"):
            cx, cz = o[k]
            for dx in (-250.0, 0.0, 250.0):
                for dz in (-250.0, 0.0, 250.0):
                    out.append(((cx * MM + dx), y, (cz * MM + dz), 300.0))
        px, pz = POST
        for k in range(-5, 6):
            d = k * BAR_HALF / 5.0
            if o["along"]:
                out.append((px * MM, y, (pz + d) * MM, 250.0))
            else:
                out.append(((px + d) * MM, y, pz * MM, 250.0))
        return tuple(out)

    def poll_pool(self):
        """Say each next step of the crate puzzle as the one before is done."""
        if not self.pool_here():
            self.pool_said = None
            return
        now = time.monotonic()
        if now < getattr(self, "pool_next", 0.0):
            return
        self.pool_next = now + 0.4
        st = self.pool_step()
        if st is None:
            return
        key = (self.scene, st[0], st[1][:40])
        said = getattr(self, "pool_said", None)
        if said is None:
            self.pool_said = key        # (coming into the room: not said till asked)
            return
        if key != said:
            # (a step only counts once it has held for a moment: a crate still sliding)
            if getattr(self, "pool_seen", None) != key:
                self.pool_seen = key
                self.pool_seen_at = now
                return
            if now - self.pool_seen_at < 1.2:
                return
            self.pool_said = key
            logging.info("pool step %s", st[0])
            self.say(("Stop. " if said[1] != st[0] or st[0] in (4, 6, 8) else "") + st[1], interrupt=True)
