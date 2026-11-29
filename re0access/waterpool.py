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

TURN = ("Rebecca turns the railing (Y to play as her): at the water controls up on the left, choose "
        "Turn the railing "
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
        if sum(1 for _a, p in objs if p[1] > -250.0) > 1:
            return None         # (the pit filled: the crates afloat, the puzzle done)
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

    def pool_billy(self):
        """Billy's (x, y, z) cm, and the crate he is standing on (a key of pool_objs) or None."""
        for nm, obj in self.game.characters():
            if nm == "Billy":
                p = self.game.local_pos(obj)
                return p
        return None

    def pool_step(self):
        """dict: n (step 1-9, 0 when off), words (the step), how (what Billy does now to get on with
        it, or ""), spot (x, z) cm to stand or None, face (way to face) or None, act (on arriving:
        "push", "climb", "jump", "walk" or None), who ("Billy"/"Rebecca"), ladder ("down"/"up" to
        use the ladder instead)."""
        o = self.pool_objs()
        if o is None:
            return None
        bp = self.pool_billy()
        S = o["silver"]
        L = o["by the ladder"]
        M = o["middle"]
        F = o["far"]
        along = o["along"]
        east = S[0] >= 798.0     # (right up against the wall: a little short and it catches on the
                                 # middle crate going back)

        def st(n, words, how="", spot=None, face=None, act=None, who="Billy", ladder=None):
            return {"n": n, "words": words, "how": how, "spot": spot, "face": face, "act": act,
                    "who": who, "ladder": ladder}
        off = st(0, "The crates are not where the guide expects them. Leave the room and come back "
                    "to put the crates and the railing back, then start again from step 1.")
        if bp is None:
            return off
        bx, by, bz = bp
        up = by > -100.0
        top = None
        if -260.0 < by <= -100.0:
            top = min(("silver", "by the ladder", "middle", "far"),
                      key=lambda k: math.hypot(o[k][0] - bx, o[k][1] - bz))
        floor = by <= -260.0
        names = {"silver": "silver crate", "by the ladder": "ladder crate", "middle": "middle crate",
                 "far": "far crate"}

        def on_top_jump(face, side):
            # (from the middle of the crate: off a corner he lands against the next crate, and
            # the game will not let him)
            cx, cz = o[top]
            return st(0, "", "Billy: turn to face %s and get down off the %s: hold up on the d-pad to "
                             "the edge, then press A." % (side, names[top]), (cx, cz), face, "jump")

        def climb(key, side, face, spot):
            return ("Billy: climb onto the %s from its %s side." % (names[key], side), spot, face, "climb")

        def go_down():
            return st(0, "", "Billy: go down the ladder into the pit.", None, None, None, "Billy", "down")

        if abs(F[0] - 700.0) > 30.0 or F[1] < 500.0:
            return off
        if L[1] >= 500.0 and M[1] >= 500.0:
            r = st(9, "Done: the three wooden crates are along the far wall. Billy climbs the ladder out "
                      "of the pit, then Rebecca chooses Fill or drain the water at the controls. The "
                      "crates float up as a bridge along the far wall: cross it from the left and turn "
                      "left for the Handle.", who="Rebecca")
            if floor:
                r.update(how="Billy: climb the ladder out of the pit.", who="Billy", ladder="up")
            return r
        fresh = L[1] < 200.0 and abs(M[0] - 700.0) < 15.0 and M[1] < 200.0
        if fresh and 200.0 <= S[1] <= 300.0 and not east:
            if along:
                return st(1, "The railing has been turned too early. " + TURN.replace("right", "left") +
                          "once, to put it back across the pit.", who="Rebecca")
            r = st(1, "Step 1 of 8. Billy pushes the silver crate right, east, until it stops against "
                      "the wall, from its left side.")
            if up:
                r.update(go_down())
            elif top == "silver":
                r.update(on_top_jump(-math.pi / 2, "left"))
            elif floor and abs(bz - S[1]) < 45.0 and bx < S[0]:
                r.update(how="Billy: push it right.", spot=(S[0] - 85.0, S[1]), face=math.pi / 2, act="push")
            elif floor:
                how, spot, face, act = climb("silver", "right", -math.pi / 2, (S[0] + 85.0, S[1]))
                r.update(how="Billy: along the gap behind the crates to its right-hand end, down the "
                             "right lane, and climb onto the silver crate from its right side.",
                         spot=spot, face=face, act=act)
            else:
                r.update(how="Billy: get down off the %s and go round to the silver crate's right side."
                             % names[top])
            return r
        if fresh and 200.0 <= S[1] <= 300.0 and east:
            if not along:
                r = st(2, "Step 2 of 8. " + TURN + "Billy first climbs onto the silver crate, out of "
                          "the railing's way.", who="Rebecca")
                if floor and bx < S[0] - 40.0 and abs(bz - S[1]) < 60.0:
                    how, spot, face, act = climb("silver", "left", math.pi / 2, (S[0] - 85.0, S[1]))
                    r.update(how=how, spot=spot, face=face, act=act, who="Billy")
                elif floor and bz < S[1] - 40.0:
                    how, spot, face, act = climb("silver", "back", 0.0, (S[0], S[1] - 85.0))
                    r.update(how=how, spot=spot, face=face, act=act, who="Billy")
                elif floor:
                    r.update(how="Billy: climb onto the silver crate.", who="Billy")
                return r
            r = st(3, "Step 3 of 8. Billy pushes the silver crate back, north, against the back wall, "
                      "from its front.")
            if top == "silver":
                r.update(on_top_jump(0.0, "the far wall"))
            elif floor and bz > S[1] + 40.0 and bx > 740.0:
                r.update(how="Billy: push it back.", spot=(S[0], S[1] + 85.0), face=math.pi, act="push")
            elif floor and bx < S[0] - 40.0:
                how, spot, face, act = climb("silver", "left", math.pi / 2, (S[0] - 85.0, S[1]))
                r.update(how=how + " Then get down off its front.", spot=spot, face=face, act=act)
            elif floor:
                how, spot, face, act = climb("silver", "back", 0.0, (S[0], S[1] - 85.0))
                r.update(how=how + " Then get down off its front.", spot=spot, face=face, act=act)
            elif up:
                r.update(go_down())
            return r
        if fresh and east and 60.0 <= S[1] < 200.0:
            if not along:
                return st(3, "The railing has been turned again. " + TURN + "once more.", who="Rebecca")
            if S[1] > 125.0:
                r = st(3, "Step 3 of 8. Keep pushing the silver crate back, north, until it stops "
                          "against the back wall.")
                if floor and bz > S[1]:
                    r.update(how="Billy: push it back.", spot=(S[0], S[1] + 85.0), face=math.pi, act="push")
                return r
            r = st(4, "Step 4 of 8. Billy pushes the ladder crate, the wooden one by the ladder, south "
                      "to the far wall, beside the far crate, from the gap behind it.")
            if floor and bz < 100.0 and bx < 680.0:
                r.update(how="Billy: in the gap behind the ladder crate, turn to face the far wall and "
                             "push.", spot=(L[0], L[1] - 85.0), face=0.0, act="push")
            elif top == "by the ladder":
                r.update(on_top_jump(math.pi, "the back wall"))
            elif top == "middle":
                r.update(how="Billy: walk left onto the ladder crate.", spot=(bx, bz), face=-math.pi / 2,
                         act="walk")
            elif top == "silver":
                r.update(on_top_jump(0.0, "the far wall"))
            elif floor and bx > 740.0 and bz < 300.0:
                how, spot, face, act = climb("middle", "right", -math.pi / 2, (M[0] + 85.0, M[1]))
                r.update(how=how + " Then walk onto the ladder crate and get down off its back.",
                         spot=spot, face=face, act=act)
            elif up:
                r.update(how="Billy: go down the ladder; the gap behind the ladder crate is at its "
                             "foot.", ladder="down")
            return r
        if fresh:
            return off
        if S[1] > 200.0 or not east:
            return off
        if L[1] < 500.0:
            if abs(L[0] - 600.0) > 20.0:
                return off
            if not along:
                return st(4, "The railing has been turned too early. " + TURN.replace("right", "left") +
                          "once, to put it back down the middle.", who="Rebecca")
            r = st(4, "Step 4 of 8. Keep pushing the ladder crate south until it stops beside the far "
                      "crate.")
            if floor and bz < L[1] and abs(bx - L[0]) < 60.0:
                r.update(how="Billy: push it.", spot=(L[0], L[1] - 85.0), face=0.0, act="push")
            return r
        # (the ladder crate is at the far wall: the middle one next)
        if M[0] < 790.0 and M[1] < 265.0 and abs(M[0] - 700.0) < 15.0:
            if along:
                r = st(5, "Step 5 of 8. " + TURN + "Billy waits in the gap along the back wall, out of "
                          "its way.", who="Rebecca")
                if floor and bz > 120.0:
                    r.update(how="Billy: walk back up the left lane to the gap along the back wall.",
                             spot=(600.0, 60.0), who="Billy")
                return r
            r = st(6, "Step 6 of 8. Billy pushes the middle crate south, from the gap behind it, until "
                      "it stops against the railing.")
            if floor and bz < M[1]:
                r.update(how="Billy: in the gap behind the middle crate, face the far wall and push.",
                         spot=(M[0], M[1] - 85.0), face=0.0, act="push")
            return r
        if M[0] < 790.0 and M[1] >= 265.0:
            if along:
                return off
            r = st(6, "Step 6 of 8. Now Billy pushes the middle crate right, east, until it stops "
                      "against the wall, from its left side.")
            if floor:
                r.update(how="Billy: push it right.", spot=(M[0] - 85.0, M[1]), face=math.pi / 2, act="push")
            return r
        if M[0] >= 790.0 and M[1] < 500.0:
            if not along:
                r = st(7, "Step 7 of 8. " + TURN + "Billy first goes back to the gap along the back wall, "
                          "away from the railing.", who="Rebecca")
                if floor and bz > 120.0:
                    r.update(how="Billy: walk up the left lane to the gap along the back wall.",
                             spot=(600.0, 60.0), who="Billy")
                return r
            r = st(8, "Step 8 of 8. Billy pushes the middle crate, now by the right wall, south to the "
                      "far wall beside the other two, from behind it, between it and the silver crate.")
            if floor:
                r.update(how="Billy: behind the middle crate, face the far wall and push.",
                         spot=(M[0], M[1] - 85.0), face=0.0, act="push")
            return r
        return off

    def pool_thing(self):
        """The puzzle in the Puzzles list: "Crate puzzle", at the place to stand for what Billy does
        next (facing the way to push, climb or jump), or the ladder, or Rebecca's controls."""
        st = self.pool_step()
        if st is None:
            return None
        rd = self.room_data
        if st["ladder"] and rd:
            want = (lambda th: th.pos[1] > -100.0) if st["ladder"] == "down" else (lambda th: th.pos[1] <= -100.0)
            lads = [th for th in rd.things if th.kind == "ledge" and want(th)]
            if lads:
                lt = lads[0]
                t = R.Thing("ledge", "Crate puzzle", lt.pos, lt.box, puzzle=True)
                for k in ("step", "step_in", "face", "face_tol", "way", "outline"):
                    if hasattr(lt, k):
                        setattr(t, k, getattr(lt, k))
                t.pool = True
                return t
        spot = st["spot"]
        if spot is None:
            if st["who"] == "Rebecca":
                x, z = CONTROLS
                y = 75.0
            else:
                o = self.pool_objs() or {}
                x, z = o.get("silver", (700.0, 250.0))
                y = -300.0
        else:
            x, z = spot
            bp = self.pool_billy()
            y = bp[1] if bp and st["act"] in ("jump", "walk") else -300.0
        r = 8.0
        t = R.Thing("check", "Crate puzzle", (x, y, z), ((x - r, y - 10.0, z - r), (x + r, y + 10.0, z + r)),
                    puzzle=True, stand=True,
                    outline=[(x - r, z - r), (x + r, z - r), (x + r, z + r), (x - r, z + r)])
        t.pool = True
        if spot is None and st["who"] == "Rebecca":
            t.face = math.pi / 2
            t.face_tol = 0.1
            pick = ("Fill or drain the water" if st["n"] == 9 else
                    "Turn the railing left" if "railing left" in st["words"] else "Turn the railing right")
            t.arrive_words = "At the water controls. Press A, then choose %s." % pick
        if st["face"] is not None:
            t.face = st["face"]
            t.face_tol = 0.06
            t.arrive_words = {"push": "Here, facing the crate. Hold up on the d-pad to push it.",
                              "climb": "Here, facing the crate. Hold up on the d-pad and press A to climb onto it.",
                              "jump": "Facing the way down. Hold up on the d-pad to the edge, then press A.",
                              "walk": "Facing that way. Hold up on the d-pad to walk across."}.get(st["act"], "Here.")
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
        nxt = self.STEP_CRATE.get(st["n"]) if st else None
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
        if not st:
            return ""
        return (st["words"] + " " + st["how"]).strip()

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
        """Say each next step of the crate puzzle as the one before is done, and what Billy does
        next as he gets on (on a crate, off it, at the gap)."""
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
        key = (self.scene, st["n"], st["words"][:40], st["how"][:40])
        said = getattr(self, "pool_said", None)
        if said is None:
            self.pool_said = key        # (coming into the room: not said till asked)
            return
        if key != said:
            # (counts only once it has held for a moment: a crate still sliding, a landing)
            if getattr(self, "pool_seen", None) != key:
                self.pool_seen = key
                self.pool_seen_at = now
                return
            if now - self.pool_seen_at < 1.2:
                return
            self.pool_said = key
            logging.info("pool step %s: %s", st["n"], st["how"])
            if key[:3] != said[:3]:
                words = ("Stop. " if said[1] in (1, 3, 4, 6, 8) else "") + st["words"] + " " + st["how"]
            else:
                words = st["how"]
            if words.strip():
                self.say(words.strip(), interrupt=True)
