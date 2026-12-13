# Kings of War 4th Edition Rules Reference (v4.1.1)

- **Official Source**: [Kings of War 4th Edition Rules | Mantic Companion](https://companion.manticgames.com/kings-of-war-4th-edition-rules/)
- **Captured**: 2026-12-10 from a logged-in free Mantic Companion account (Rules version `4.1.1`).
- **Scope**: Structured rules summary for RankSight's geometry, LOS, Movement, Charge, and Terrain design.
- **Access Boundary (Free vs. Premium)**:
  - **Included below (readable on free account)**: Chapters 1–9, 11–13, 17 (`a–h`, `k`).
  - **Premium-gated on Mantic Companion (not captured verbatim here)**: Chapter 10 Special Rule bodies (`Fly`, `Pathfinder`, `Leaper`, `Nimble`, `Strider`, `Wild Charge (n)`, `Yielding`, etc. — only rule names are listed in the free tier), Chapter 14 (`Advanced Kings of War`), Chapter 15 (`Scenarios`), Chapter 16 (`Complex Cases and Clarifications`), and Chapter 17 (`i–j` Arcane Libraries).

---

## 1. Units, Base Sizes, Facings, Arcs & Measuring (`?chapter=2`, `?chapter=17#rules_section_188`)

### 1.1 Standard Base Sizes (mm, width × depth)
Source: [Unit Types (`?chapter=2#rules_section_19`)](https://companion.manticgames.com/kings-of-war-4th-edition-rules/?chapter=2#rules_section_19)

| Unit Type | Single | Troop | Regiment | Horde |
| --- | --- | --- | --- | --- |
| Infantry | 40×40 | 100×40 | 100×80 | 200×80 |
| Infantry (Heavy) | 40×40 | 125×50 | 125×100 | 250×100 |
| Large Infantry | 40×40 | 120×40 | 120×80 | 240×80 |
| Large Infantry (Monstrous) | 50×50 | 150×50 | 150×100 | 300×100 |
| Cavalry | 50×50 | 125×50 | 125×100 | 250×100 |
| Large Cavalry | 50×50 | 150×50 | 150×100 | 300×100 |
| Chariot | 50×100 | — | 150×100 | — |
| Monster | 50×50 (some `Mon/Cht` 50×100) | — | — | — |
| Monster (Titan) | 75×75 | — | — | — |
| War Engine | 50×50 (decorative crew ignored) | — | — | — |

- **Heroes**: `(Hero/Inf)` or `(Hero/Lrg Inf)` = 40×40 (4E change from 20/25 mm); `(Hero/Mon) Inf` / `(Hero/Cav)` / `(Hero/Lrg Cav)` / `(Hero/Mon)` / `(Hero/War Eng)` = 50×50; `(Hero/Cht)` = 50×100; `(Hero/Titan)` = 75×75.

### 1.2 Facings, Arcs & Reference Points
Sources: [`?chapter=2#rules_section_21`..`24`](https://companion.manticgames.com/kings-of-war-4th-edition-rules/?chapter=2#rules_section_21)

- **Four facings**: **Front**, **Rear**, **Left Flank**, **Right Flank**.
- **Arcs**: Each facing has an **arc** bounded by imaginary lines extending at **45°** outward from the two corners of that facing.
- **Unit's centre-point**: Intersection of the base's two diagonals (used for pivoting, hills, and cover).
- **Facing's mid-point**: Exact midpoint of each base edge (used for flank/rear determination, charge alignment, and cover).

### 1.3 Measuring Distances (`?chapter=2#rules_section_28`)
- Any distance may be measured at any time.
- Distance between two units = **distance between the two nearest points of their bases** (unless specified otherwise).
- Avoid ending non-charge moves in base-to-base contact with enemy units; if unavoidable, explicitly clarify the units are **not Engaged**. Friendly units may touch base-to-base.

---

## 2. Height, Line of Sight (LOS) & Cover (`?chapter=2`, `?chapter=5`, `?chapter=6`)

### 2.1 Default Unit Heights (`?chapter=2#rules_section_26`)

| Unit Type | Default Height |
| --- | --- |
| Infantry | 2 |
| Large Infantry | 3 |
| Cavalry | 3 |
| Large Cavalry | 4 |
| Chariots | 4 |
| Monsters | 5 |
| War Engines | 2 |

- A Hero's height matches its type unless overridden by its profile (e.g. `Height (n)`).

### 2.2 Arc of Sight & Drawing LOS (`?chapter=2#rules_section_25`, `#rules_section_27`)
1. **Front Arc Gate**: A unit can normally only see targets **at least partially within its Front Arc** (flank and rear arcs are blind).
2. **Sightline**: Draw an imaginary straight line from **any point on the observer's front facing** to **any point on the target's base** (does not have to be the shortest line).
3. **Clear / Blocked by Height**:
   - No intervening unit base or terrain feature crossed → **LOS is clear**.
   - Intervening unit or terrain is **strictly shorter** than **either** the observer or the target (`blocker < max(observer, target)`) → **does NOT block LOS**.
   - Any intervening unit or terrain is **equal to or taller than BOTH** the observer and the target (`blocker >= max(observer, target)`) → **blocks that line**.
4. **Terrain Exception (`?chapter=5#rules_section_63`)**:
   - Terrain blocks LOS to units *behind* it just like a unit of the same Height.
   - If a unit has **any part of its base inside an area of terrain**, that terrain does **not** block LOS *to* that part of the unit.
   - While **any part of a unit's front facing** is inside an area of terrain, that unit ignores that terrain when drawing LOS *from* that part of its base.
5. **Hills (`?chapter=5#rules_section_64`)**:
   - A unit whose **centre-point** is on a hill's footprint adds the hill's Height to its own Height.
6. **Tabletop tie-breaker**: If players are unsure, roll a die (4+ can see, 3 or less cannot).

### 2.3 Cover (Ranged Phase, `?chapter=6#rules_section_75`..`77`)
- Provides `-1` to hit on Ranged attacks (non-stacking).
- Draw lines from the firer's **front facing mid-point** to the **target facing whose arc contains the firer's front facing mid-point**. Target has cover if:
  1. Fewer than **half** of that target facing can be reached without being blocked or passing over intervening units/terrain; **or**
  2. Target's **centre-point** is inside agreed cover-granting Difficult Terrain (unless target is `>= 3` Height levels taller than that Difficult Terrain).
- **Exceptions**:
  - Intervening units/terrain **3 or more Height levels smaller** than either firer or target give **no cover**.
  - A unit standing on a hill **ignores that hill** for cover.
  - A firer ignores Difficult Terrain containing its **centre-point** (unless the target's centre-point is in the same piece).
  - A firer ignores any **Obstacle** its front facing is in contact with.

---

## 3. Movement Phase (`?chapter=4`, `?chapter=7`, `?chapter=8`, `?chapter=9`)

### 3.1 Movement Orders (`?chapter=4#rules_section_30`)

| Order | Max Translation | Pivots (around centre-point) | Notes / Restrictions |
| --- | --- | --- | --- |
| **Halt!** | 0 | 0 | Grants `+1 Aiming` to Ranged attacks; valid when Engaged. |
| **Change Facing!** | 0 | Any angle (stationary) | Valid when Wavering; not when Engaged. |
| **Back!** | `0.5 × Speed` straight back | Up to **1** pivot, `≤ 90°` (at any point) | Valid when Wavering. |
| **Sidestep!** | `0.5 × Speed` straight left or right | Up to **1** pivot, `≤ 90°` (at any point) | Not when Wavering or Engaged. |
| **Advance!** | `1 × Speed` straight forward | Up to **2** pivots, each `≤ 90°` (at any point) | Not when Wavering or Engaged. |
| **At the Double!** | `2 × Speed` straight forward | Up to **1** pivot, `≤ 90°` (at any point) | No ranged attacks/spells this Turn; Difficult Terrain & Obstacles count as Blocking; unavailable to War Engines. |
| **Charge!** | See §3.3 (range check `≤ 2 × Speed`) | Up to **1** pivot, `≤ 90°` | Requires LOS; unavailable to War Engines or Engaged units. |
| **Reform!** | Engaged-only alignment | — | Only if Engaged on **one facing only**. |
| **Withdraw!** | `2D6"` straight back after Nerve test | Optional 90°/180° to face enemy first | Only if Engaged on **one facing only**. |

- **Wavering (`?chapter=8#rules_section_94`)**: May only receive `Halt!`, `Change Facing!`, or `Back!`; no ranged attacks.
- **Engaged (`?chapter=4#rules_section_46`)**: May only receive `Halt!`, `Reform!`, or `Withdraw!`.

### 3.2 Interpenetration & Pivoting (`?chapter=4#rules_section_39`)
- **Friendly units**: Straight non-charge moves may pass *through* friendly units, but may **never end** overlapping any unit. **During a Charge**, friendly units count as **Blocking Terrain** (except friendly units simultaneously charging/Reforming against the same target).
- **Enemy units**: Always block movement.
- **Pivoting**: A unit pivoting around its **centre-point** may sweep through **friends, enemies, all terrain (including Blocking Terrain), and the table edge**, provided it **ends its pivot (and its entire move)** clear of all units and Blocking Terrain and completely on the table.

### 3.3 Charge! (`?chapter=4#rules_section_40`..`46`, `?chapter=7#rules_section_82`)
1. **Eligibility**:
   - Charger is **not Engaged** and **not Wavering** (and not a War Engine).
   - Charger has **LOS** to the target (target at least partially in Front Arc + unblocked sightline).
   - Base-to-base **distance ≤ `2 × Speed`**.
   - Fewer than **two** friendly units are already Engaged on that target facing.
   - Physical path and landing space exist.
2. **Flank & Rear determination (`#rules_section_41`)**: Determined by **which arc of the target the charger's front facing mid-point starts in** (Flank = 2× attacks, Rear = 3× attacks).
3. **Charge Movement (`#rules_section_42`..`44`)**:
   - Moves forward **without measuring actual path length covered** (range was already validated in step 1); may make **up to one pivot ≤ 90°** from original facing at any point during the move.
   - Must avoid Blocking Terrain, enemies, and non-simultaneous friends (friends who received `Halt!` while engaged also block).
   - **Corner-to-corner** contact is **not** a valid charge.
   - On contact: turn to **align flush** with the contacted target facing, then **slide sideways** to centre the charger's front facing mid-point against the target facing's mid-point (as close as possible; for 2 units on the same facing, centre both symmetrically without crossing paths).
4. **Hindered Charge (`?chapter=7#rules_section_82`)**: `-1` to hit in Combat (non-stacking) if any part of the charge move (including pivot, align, or slide) passes through or ends over Difficult Terrain or an Obstacle.

### 3.4 Special Unit Types (`?chapter=9`)
- **War Engines (`#rules_section_99`..`102`)**: Cannot `At the Double!` or `Charge!`; treat Obstacles as Blocking Terrain (unless `Yielding`); attacks against them always count as Rear (3× attacks).
- **Individuals (`#rules_section_103`..`106`)**: Unless Engaged, may **pivot to face any direction for free** before receiving an order in the Movement Phase.

---

## 4. Terrain (`?chapter=5`)

| Category | Movement Effect | Charge Effect | LOS / Height |
| --- | --- | --- | --- |
| **Blocking Terrain** | Cannot move across; may pivot *through* if ending clear | Blocks path; must go around | Blocks LOS if `Height >= max(obs, tgt)` (Buildings typically `8`, high walls `2`) |
| **Difficult Terrain** | Normal move allowed; treated as **Blocking** on `At the Double!` | Allowed, causes **Hindered (`-1`)** | Blocks LOS across/behind if tall enough (Woods `8`, tall crops `2`, low crops/rocky `1`, rivers/lakes `0`); ignored for rays starting/ending inside |
| **Obstacles** (`≤ 1"` thick & `≤ 1"` high) | Normal move allowed (except War Engines); treated as **Blocking** on `At the Double!` | Allowed, causes **Hindered (`-1`)** | **Height `1`** by definition; blocks LOS only if both endpoints have effective Height `≤ 1` |
| **Hills** | No movement penalty | No movement penalty | Typical Height `3` (High Hill `5`); unit with **centre-point** on hill adds Hill Height to its own Height |
| **Decorative Terrain** | Ignored | Ignored | Ignored |

- **Custom Terrain Height guideline (`?chapter=5#rules_section_62`)**: 1 Height level per full inch of physical height (rounded down).
