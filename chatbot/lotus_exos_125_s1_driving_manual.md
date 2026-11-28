# Lotus Exos 125 S1 — Driver's & Setup Manual

> **Synthetic document.** This manual was written as a knowledge base for a driver-coaching chatbot. It is not an official Lotus publication. All numbers (ranges, baselines, lap-time estimates) are illustrative and should be replaced with values from your simulator or telemetry where they differ.

| | |
|---|---|
| **Document ID** | EXOS-125-S1-DM |
| **Revision** | 1.0 |
| **Applies to** | Lotus Exos 125, Stage 1 (S1) specification |
| **Audience** | Drivers, race engineers, coaching software |
| **Parameters covered** | 62 |

---

## How to Use This Manual

Every setup parameter has its own entry with the same six fields, so you can jump straight to the one you need:

- **What it is** — one-sentence definition
- **Range / Baseline** — the adjustable window and the recommended starting value
- **Raise it when** — symptoms that call for a higher value
- **Lower it when** — symptoms that call for a lower value
- **Side effects** — what you give up
- **Pit-wall tip** — a short note from the engineers

If you have a handling problem and don't know which parameter to touch, go to [Section 14 — Symptom Finder](#14-symptom-finder).

### The Five Golden Rules

1. **One change at a time.** Change two things and you learn nothing.
2. **Three clean laps before you judge.** Lap one after a change is always a lie.
3. **Tyres first.** No setup works on tyres outside their temperature and pressure window.
4. **Fix the slow corners mechanically, the fast corners aerodynamically.** Below about 130 km/h the wings are passengers.
5. **Write it down.** Every change, every lap time, every feeling.

---

## Table of Contents

1. [Meet the Car](#1-meet-the-car)
2. [Cockpit Drill and Driving Technique](#2-cockpit-drill-and-driving-technique)
3. [Gearbox and Final Drive](#3-gearbox-and-final-drive)
4. [Aerodynamics](#4-aerodynamics)
5. [Tyres](#5-tyres)
6. [Fuel](#6-fuel)
7. [Brakes](#7-brakes)
8. [Alignment: Camber and Toe](#8-alignment-camber-and-toe)
9. [Differential](#9-differential)
10. [Anti-Roll Bars](#10-anti-roll-bars)
11. [Springs, Ride Height, Bump Stops and Packers](#11-springs-ride-height-bump-stops-and-packers)
12. [Dampers](#12-dampers)
13. [Force Feedback](#13-force-feedback)
14. [Symptom Finder](#14-symptom-finder)
15. [Baseline Setup Sheets](#15-baseline-setup-sheets)
16. [Frequently Asked Questions](#16-frequently-asked-questions)
17. [Glossary](#17-glossary)
18. [Appendix: Full Parameter Index](#18-appendix-full-parameter-index)

---

## 1. Meet the Car

The Exos 125 is a single-seat, open-wheel track car built around a carbon-fibre tub and a naturally aspirated V8. The S1 specification is the more approachable of the two stages: slightly softer power delivery and a more forgiving aero balance, but still a car that generates more grip the faster you go.

| Item | Value (illustrative) |
|---|---|
| Engine | 3.5-litre naturally aspirated V8 |
| Peak power | approx. 640 hp |
| Rev limit | 10,800 rpm |
| Shift point | 10,400–10,600 rpm |
| Dry weight | approx. 650 kg |
| Gearbox | 6-speed sequential, paddle shift |
| Drive | Rear-wheel drive, adjustable limited-slip differential |
| Rear tyre rolling radius | approx. 0.33 m |
| Fuel tank | 120 L |

**Character in one line:** nervous when driven slowly, planted when driven with commitment. The car rewards drivers who trust the downforce.

### Corner naming used in this manual

| Code | Corner |
|---|---|
| FL | Front-left |
| FR | Front-right |
| RL | Rear-left |
| RR | Rear-right |

---

## 2. Cockpit Drill and Driving Technique

### 2.1 Out-lap procedure

1. Leave the pits in 1st gear; short-shift to 3rd before using full throttle.
2. Weave gently on the straights to put heat in the front tyres.
3. Brake hard two or three times in a straight line to warm the discs.
4. Do not push until tyre temperatures read above 75 °C on all four corners.

### 2.2 Braking

- Hit the pedal hard at the start of the zone, when downforce is highest, then **bleed off pressure as the speed drops**. Holding peak pressure all the way to the apex locks the fronts.
- Downshift late. A downshift at high rpm with the rears lightly loaded will snap the car sideways.
- Trail a small amount of brake to the apex to keep weight on the nose.

### 2.3 Cornering

- **Slow corners (under 130 km/h):** mechanical grip only. Be patient, rotate the car early, straighten the wheel before full throttle.
- **Fast corners (over 200 km/h):** the aero is working. A confident lift is safer than a nervous brake; a sudden lift mid-corner transfers weight forward and can spin the car.

### 2.4 Throttle

- Squeeze, don't stamp. In 1st to 3rd gear the engine will spin the rears at any rpm above 7,000.
- If the rear steps out on exit, hold the throttle steady and unwind the steering. Lifting completely usually makes it worse.

### 2.5 Shifting

- Upshift at 10,400–10,600 rpm. Running to the limiter costs time.
- Short-shift in wet or low-grip conditions to calm the rear.

---

## 3. Gearbox and Final Drive

Speeds below assume the baseline final drive (3.900) at 10,800 rpm. Formula:

`speed (km/h) = rpm ÷ (gear ratio × final drive) × 0.1244`

**General rule for all gear ratios:** a *numerically higher* ratio is a *shorter* gear (more acceleration, less top speed). A *numerically lower* ratio is a *longer* gear.

### 3.1 First-gear ratio

- **What it is:** the ratio used for standing starts and the slowest hairpins.
- **Range / Baseline:** 2.500–3.200 / **2.846** (approx. 121 km/h at the limiter)
- **Raise it when:** the car bogs down off the line or out of hairpins.
- **Lower it when:** you get uncontrollable wheelspin at launch, or you never use 1st during a lap and want a smoother step to 2nd.
- **Side effects:** a very short 1st makes the 1st-to-2nd gap wide and unsettles the car on the upshift.
- **Pit-wall tip:** on most circuits 1st is a launch gear only. Set it for the start, then forget it.

### 3.2 Second-gear ratio

- **What it is:** the main hairpin and chicane gear.
- **Range / Baseline:** 1.950–2.500 / **2.200** (approx. 157 km/h)
- **Raise it when:** the engine drops below 7,000 rpm at the apex of the slowest corner.
- **Lower it when:** you hit the limiter before the corner exit kerb, or traction is poor on exit.
- **Side effects:** shorter 2nd means more wheelspin and an extra shift on exit.
- **Pit-wall tip:** tune 2nd for the single most important slow corner — usually the one leading onto the longest straight.

### 3.3 Third-gear ratio

- **What it is:** medium-speed corner gear.
- **Range / Baseline:** 1.600–2.050 / **1.800** (approx. 191 km/h)
- **Raise it when:** medium corners feel flat on exit.
- **Lower it when:** you need to upshift mid-corner.
- **Side effects:** changes the spacing to both 2nd and 4th; check both gaps.
- **Pit-wall tip:** a mid-corner upshift is the most common sign of a 3rd gear that is too short.

### 3.4 Fourth-gear ratio

- **What it is:** fast-corner and short-straight gear.
- **Range / Baseline:** 1.350–1.700 / **1.500** (approx. 230 km/h)
- **Raise it when:** acceleration between medium corners feels lazy.
- **Lower it when:** the car is on the limiter through fast sweepers.
- **Side effects:** a short 4th can make fast corners twitchy on throttle.
- **Pit-wall tip:** aim for 9,000–10,000 rpm at the apex of your fastest 4th-gear corner.

### 3.5 Fifth-gear ratio

- **What it is:** the bridge between corner gears and top gear.
- **Range / Baseline:** 1.150–1.450 / **1.286** (approx. 268 km/h)
- **Raise it when:** the rpm drop from 4th to 5th is more than about 1,500 rpm.
- **Lower it when:** the drop from 5th to 6th is too large.
- **Side effects:** none on its own; it only matters relative to 4th and 6th.
- **Pit-wall tip:** place 5th so the rpm drops on the 4-5 and 5-6 shifts are roughly equal.

### 3.6 Sixth-gear ratio

- **What it is:** top gear; sets maximum speed.
- **Range / Baseline:** 1.000–1.300 / **1.130** (approx. 305 km/h)
- **Raise it when:** you never get near the limiter on the longest straight.
- **Lower it when:** you hit the limiter before the braking board.
- **Side effects:** too long a 6th wastes acceleration; too short costs top speed and engine life.
- **Pit-wall tip:** ideal is touching the limiter 20–50 m before the braking point, *with a slipstream*.

### 3.7 Final-drive ratio

- **What it is:** a single ratio that multiplies every gear.
- **Range / Baseline:** 3.400–4.400 / **3.900**
- **Raise it when:** the circuit is tight and you never reach top speed — all six gears get shorter at once.
- **Lower it when:** the circuit has long straights and every gear feels short.
- **Side effects:** shifts every corner's rpm; re-check 2nd gear in the slowest corner afterwards.
- **Pit-wall tip:** change final drive first to suit the track, then fine-tune individual gears.

---

## 4. Aerodynamics

Downforce rises with the square of speed. Wing changes are barely felt in hairpins and dominate in fast corners. **Aero balance** is the front share of total downforce; moving it forward adds front grip (and risk of oversteer) at speed.

### 4.1 Front-wing angle

- **What it is:** angle of the front wing flap; controls front downforce.
- **Range / Baseline:** 0–25 clicks / **12**
- **Raise it when:** the car understeers in medium and fast corners; the nose won't bite on turn-in at speed.
- **Lower it when:** the rear is nervous or snaps in fast corners; the car is unstable under high-speed braking.
- **Side effects:** small drag increase; more front downforce also disturbs airflow to the rear.
- **Pit-wall tip:** one click is a meaningful change. This is the fastest way to trim high-speed balance during a session.

### 4.2 Rear-wing angle

- **What it is:** angle of the rear wing main plane; controls rear downforce and most of the car's drag.
- **Range / Baseline:** 0–30 clicks / **16**
- **Raise it when:** the rear slides in fast corners; traction is poor out of medium-speed corners; the car is unstable under braking from high speed.
- **Lower it when:** you are slow on the straights; the car understeers at speed and you have no front wing left to add.
- **Side effects:** each click costs roughly 1.5 km/h of top speed (illustrative).
- **Pit-wall tip:** set rear wing for the circuit (straight-line speed vs. cornering), then balance the car with the front wing.

---

## 5. Tyres

### 5.1 Tyre compound

- **What it is:** the rubber specification fitted to all four wheels.
- **Options / Baseline:** Soft, Medium, Hard / **Medium**

| Compound | Peak grip | Operating window | Typical life | Best for |
|---|---|---|---|---|
| Soft | Highest | 85–105 °C | 8–12 laps | Qualifying, cool tracks, short stints |
| Medium | Middle | 90–110 °C | 18–25 laps | Most races; default choice |
| Hard | Lowest | 95–120 °C | 35+ laps | Hot tracks, long stints, abrasive surfaces |

- **Go softer when:** tyres won't reach temperature, or you need one fast lap.
- **Go harder when:** tyres overheat or grain within a few laps.
- **Pit-wall tip:** a hard tyre in its window beats a soft tyre outside it.

### 5.2 Tyre pressures

Pressures are set **cold**; the target is the **hot** pressure after three or four laps. Hot target for this car: **21.0–22.0 psi front, 19.5–20.5 psi rear**.

General behaviour for every corner:

- **Higher pressure:** sharper response, less rolling resistance, smaller contact patch, tyre heats in the centre, less grip over bumps.
- **Lower pressure:** larger contact patch, more mechanical grip, vaguer response, tyre heats on the shoulders, risk of overheating on long runs.

| Parameter | Range (cold) | Baseline (cold) | Notes |
|---|---|---|---|
| **Front-left tyre pressure** | 14.0–24.0 psi | **18.0 psi** | On clockwise circuits the FL is the hardest-worked front; it gains the most pressure. Start 0.5 psi lower than FR if it overshoots. |
| **Front-right tyre pressure** | 14.0–24.0 psi | **18.0 psi** | Hardest-worked front on anticlockwise circuits. |
| **Rear-left tyre pressure** | 13.0–23.0 psi | **16.5 psi** | Loaded outer rear on clockwise circuits; watch for overheating on traction zones. |
| **Rear-right tyre pressure** | 13.0–23.0 psi | **16.5 psi** | Loaded outer rear on anticlockwise circuits. |

- **Raise a pressure when:** hot pressure is below target; the tyre's shoulders are hotter than its centre; the steering feels lazy.
- **Lower a pressure when:** hot pressure is above target; the centre of the tyre is hotter than the shoulders; the car skips over bumps.
- **Pit-wall tip:** adjust cold pressure by the same amount you missed the hot target. 1 psi over hot means take 1 psi out cold.

---

## 6. Fuel

### 6.1 Fuel quantity

- **What it is:** litres of fuel on board at the start of a run.
- **Range / Baseline:** 5–120 L / **30 L**
- **Consumption (illustrative):** approx. 2.9 L per lap on a 4.5 km circuit.
- **Weight effect:** 10 L weighs about 7.4 kg and costs roughly 0.25 s per lap.
- **Raise it when:** the stint is longer than your current load covers. Formula: `laps × consumption + 1 lap reserve`.
- **Lower it when:** qualifying — carry out-lap, flying lap, in-lap, plus 2 L.
- **Side effects:** heavy fuel lowers ride height, lengthens braking distances, and increases tyre wear. The car gains oversteer as fuel burns off.
- **Pit-wall tip:** always test your race setup on race fuel. A car balanced on 10 L will understeer on 80 L.

---

## 7. Brakes

### 7.1 Front brake bias

- **What it is:** the percentage of total braking force sent to the front axle.
- **Range / Baseline:** 50–70 % / **58 %**
- **Raise it (move forward) when:** the rear locks or the car wants to spin under braking; the car is unstable on corner entry.
- **Lower it (move rearward) when:** the front wheels lock and the car pushes straight on; you want more rotation on entry.
- **Side effects:** too far forward lengthens braking distances and flat-spots front tyres; too far rearward makes the car spin under trail-braking.
- **Pit-wall tip:** move it in 0.5 % steps. As fuel burns off and the rear gets lighter, move bias forward by about 0.5 % per 30 L.

---

## 8. Alignment: Camber and Toe

### 8.1 Camber

**Camber** is the tilt of the wheel seen from the front. Negative camber means the top of the tyre leans in toward the car. All values on this car are negative.

General behaviour for every corner:

- **More negative camber:** more grip mid-corner on the loaded tyre; less straight-line braking and traction grip; inner edge runs hotter and wears faster.
- **Less negative camber:** better braking and traction; less peak cornering grip; outer edge runs hotter.

Target: hot inner-edge temperature **7–10 °C** above the outer edge at the front, **4–7 °C** at the rear.

| Parameter | Range | Baseline | Notes |
|---|---|---|---|
| **Front-left camber** | −4.0° to −1.0° | **−3.2°** | Add negative camber if the FL outer edge overheats in long right-handers. |
| **Front-right camber** | −4.0° to −1.0° | **−3.2°** | Add negative camber if the FR outer edge overheats in long left-handers. |
| **Rear-left camber** | −3.0° to −0.5° | **−1.8°** | Reduce negative camber if traction out of slow corners is poor. |
| **Rear-right camber** | −3.0° to −0.5° | **−1.8°** | Keep within 0.2° of RL unless the circuit is heavily one-directional. |

- **Pit-wall tip:** asymmetric camber is allowed and useful on circuits with mostly one corner direction — run more negative on the outside wheels.

### 8.2 Toe

**Toe** is the direction the wheels point seen from above. **Toe-in** (positive): fronts of the tyres point toward each other. **Toe-out** (negative): they point apart.

| Parameter | Range | Baseline | Effect of moving toward toe-out | Effect of moving toward toe-in |
|---|---|---|---|---|
| **Front-left toe** | −0.30° to +0.30° | **−0.08°** | Sharper turn-in, more wander on straights | Calmer steering, lazier turn-in |
| **Front-right toe** | −0.30° to +0.30° | **−0.08°** | Sharper turn-in, more wander on straights | Calmer steering, lazier turn-in |
| **Rear-left toe** | 0.00° to +0.50° | **+0.20°** | More rotation, less rear stability | More stability on throttle and under braking |
| **Rear-right toe** | 0.00° to +0.50° | **+0.20°** | More rotation, less rear stability | More stability on throttle and under braking |

- **Side effects:** any toe away from zero scrubs speed on the straights and adds tyre heat and wear.
- **Pit-wall tip:** keep left and right toe equal on each axle. Rear toe-in is the cheapest stability you can buy; use it before adding rear wing.

---

## 9. Differential

The limited-slip differential controls how tightly the two rear wheels are tied together. 0 % behaves like an open differential; 100 % behaves like a locked axle.

### 9.1 Differential power locking

- **What it is:** how much the differential locks **on throttle**.
- **Range / Baseline:** 0–100 % / **45 %**
- **Raise it when:** the inside rear spins up on corner exit; traction is poor out of slow corners.
- **Lower it when:** the car understeers on power, or snaps into oversteer as both rears break loose together.
- **Side effects:** high locking gives strong drive but makes any slide sudden and harder to catch.
- **Pit-wall tip:** raise in 5 % steps until inside wheelspin stops, then go back one step.

### 9.2 Differential coast locking

- **What it is:** how much the differential locks **off throttle** (lifting and braking).
- **Range / Baseline:** 0–100 % / **30 %**
- **Raise it when:** the car is loose on corner entry; the rear steps out when you lift mid-corner.
- **Lower it when:** the car won't rotate on entry; it understeers from turn-in to apex.
- **Side effects:** high coast locking makes the car stable but stubborn; low makes it agile but nervous.
- **Pit-wall tip:** coast locking is the first thing to try for lift-off oversteer.

---

## 10. Anti-Roll Bars

Anti-roll bars link the left and right wheels on an axle and resist body roll. They act **only in corners**, so they change balance without affecting straight-line ride. Rule: **stiffen the end you want to have less grip.**

### 10.1 Front anti-roll-bar stiffness

- **What it is:** roll resistance at the front axle.
- **Range / Baseline:** 1–11 (soft to stiff) / **6**
- **Raise it when:** the car oversteers mid-corner; the front feels slow to respond in quick direction changes.
- **Lower it when:** the car understeers mid-corner; the front skips over kerbs.
- **Side effects:** a stiffer front bar sharpens response but reduces front grip on bumpy surfaces.
- **Pit-wall tip:** best tool for mid-corner balance in slow and medium corners.

### 10.2 Rear anti-roll-bar stiffness

- **What it is:** roll resistance at the rear axle.
- **Range / Baseline:** 1–11 (soft to stiff) / **4**
- **Raise it when:** the car understeers mid-corner and on exit; you want more rotation.
- **Lower it when:** the car oversteers mid-corner or on power; the inside rear lifts and spins on exit.
- **Side effects:** a stiff rear bar hurts traction out of slow corners.
- **Pit-wall tip:** if exit oversteer and inside wheelspin appear together, soften the rear bar before touching the differential.

---

## 11. Springs, Ride Height, Bump Stops and Packers

### 11.1 Spring stiffness

Springs carry the car's weight and control how much it moves under braking, acceleration, and aero load. On a downforce car, springs must be stiff enough to keep the floor at a consistent height.

General behaviour:

- **Stiffer:** stable aero platform, sharper response; less mechanical grip, harsher over bumps and kerbs.
- **Softer:** more mechanical grip and kerb compliance; more pitch and roll, risk of bottoming at speed.
- **Balance:** stiffer front adds understeer; stiffer rear adds oversteer.

| Parameter | Range | Baseline | Notes |
|---|---|---|---|
| **Front-left spring stiffness** | 120–220 N/mm | **170 N/mm** | Stiffen if the nose dives and the floor touches under braking. |
| **Front-right spring stiffness** | 120–220 N/mm | **170 N/mm** | Keep equal to FL. |
| **Rear-left spring stiffness** | 90–180 N/mm | **130 N/mm** | Soften for traction out of slow corners. |
| **Rear-right spring stiffness** | 90–180 N/mm | **130 N/mm** | Keep equal to RL. |

- **Pit-wall tip:** change springs in 10 N/mm steps. After a spring change, re-check ride height (rod length).

### 11.2 Suspension rod length (ride height)

Push-rod length sets the static ride height at each corner. A longer rod raises that corner. **Rake** is the rear ride height minus the front; more rake increases underfloor downforce and moves aero balance forward.

| Parameter | Range | Baseline | Resulting ride height |
|---|---|---|---|
| **Front-left suspension rod length** | 0–40 clicks | **14** | approx. 22 mm front |
| **Front-right suspension rod length** | 0–40 clicks | **14** | approx. 22 mm front |
| **Rear-left suspension rod length** | 0–40 clicks | **24** | approx. 42 mm rear |
| **Rear-right suspension rod length** | 0–40 clicks | **24** | approx. 42 mm rear |

Each click is approximately 1 mm of ride height.

- **Lengthen (raise) when:** the floor strikes the track on straights or over kerbs; the car is unpredictable over bumps.
- **Shorten (lower) when:** the car feels lazy and rolls too much; you want more downforce and the track is smooth.
- **Raise the rear only when:** you want more front-end bite at speed (more rake).
- **Lower the rear only when:** the rear is nervous at high speed or you want less drag.
- **Side effects:** too low and the floor stalls — downforce vanishes suddenly, usually at the worst moment.
- **Pit-wall tip:** always keep left and right equal on an axle. Unequal rod lengths change corner weights and make the car behave differently in left and right turns.

### 11.3 Bump-stop stiffness

Bump stops are progressive rubber springs that engage near the end of suspension travel. They stop the car bottoming out under peak aero load.

| Parameter | Range | Baseline |
|---|---|---|
| **Front-left bump-stop stiffness** | 200–1200 N/mm | **600 N/mm** |
| **Front-right bump-stop stiffness** | 200–1200 N/mm | **600 N/mm** |
| **Rear-left bump-stop stiffness** | 200–1200 N/mm | **500 N/mm** |
| **Rear-right bump-stop stiffness** | 200–1200 N/mm | **500 N/mm** |

- **Raise it when:** the floor still hits the track at high speed even after the bump stop engages.
- **Lower it when:** the car becomes abruptly stiff and loses grip in fast corners or big compressions.
- **Side effects:** a very stiff bump stop acts like a wall — the tyre takes the entire load and grip falls off sharply. Front stops engaging cause sudden high-speed understeer; rear stops engaging cause sudden high-speed oversteer.

### 11.4 Packer range

The packer sets the gap before the bump stop engages. A **larger** packer range means **more free travel** before contact.

| Parameter | Range | Baseline |
|---|---|---|
| **Front-left packer range** | 0–40 mm | **16 mm** |
| **Front-right packer range** | 0–40 mm | **16 mm** |
| **Rear-left packer range** | 0–60 mm | **32 mm** |
| **Rear-right packer range** | 0–60 mm | **32 mm** |

- **Raise it when:** the suspension hits the bump stops too early — the car feels harsh in fast corners and under braking.
- **Lower it when:** the floor touches the ground before the bump stops engage.
- **Pit-wall tip:** packers and ride height work as a pair. If you lower the car by 3 mm, reduce packer range by about the same or you'll bottom on the floor instead of the stops.

---

## 12. Dampers

Dampers control **how fast** the suspension moves; springs control how far. There are four adjustments per corner:

| Setting | Controls | Felt during |
|---|---|---|
| **Slow compression** (slow bump) | Suspension compressing slowly | Braking, turn-in, roll — driver inputs |
| **Slow rebound** | Suspension extending slowly | Releasing the brake, corner exit, weight coming off a tyre |
| **Fast compression** (fast bump) | Suspension compressing quickly | Kerbs and bumps |
| **Fast rebound** | Suspension extending quickly | After kerbs and bumps |

"Slow" and "fast" refer to **damper shaft speed**, not car speed. Slow settings tune handling balance; fast settings tune kerb and bump behaviour.

All damper settings: **range 0–20 clicks, higher is stiffer.** Keep left and right equal on each axle unless the manual says otherwise.

### 12.1 Fast compression damping

| Parameter | Baseline |
|---|---|
| **Front-left fast compression damping** | **8** |
| **Front-right fast compression damping** | **8** |
| **Rear-left fast compression damping** | **7** |
| **Rear-right fast compression damping** | **7** |

- **Raise it when:** the car crashes through its travel over kerbs and bottoms out.
- **Lower it when:** the car is thrown into the air by kerbs or skips sideways over bumps.
- **Pit-wall tip:** on kerb-heavy circuits, soften fast compression by 2–3 clicks before changing anything else.

### 12.2 Slow compression damping

| Parameter | Baseline |
|---|---|
| **Front-left slow compression damping** | **10** |
| **Front-right slow compression damping** | **10** |
| **Rear-left slow compression damping** | **8** |
| **Rear-right slow compression damping** | **8** |

- **Raise front when:** the nose dives too quickly under braking; turn-in feels vague and delayed.
- **Lower front when:** the car understeers on turn-in; the fronts lock easily at the start of braking.
- **Raise rear when:** the rear squats too much on throttle; the car feels sloppy on exit.
- **Lower rear when:** the car snaps into oversteer when you apply power.
- **Pit-wall tip:** slow compression is the main tool for corner-**entry** behaviour at the front and corner-**exit** behaviour at the rear.

### 12.3 Fast rebound damping

| Parameter | Baseline |
|---|---|
| **Front-left fast rebound damping** | **9** |
| **Front-right fast rebound damping** | **9** |
| **Rear-left fast rebound damping** | **8** |
| **Rear-right fast rebound damping** | **8** |

- **Raise it when:** the car bounces or oscillates after a kerb or bump.
- **Lower it when:** the wheel can't follow the road after a bump and the tyre loses contact (the car "jacks down" over a series of bumps).
- **Pit-wall tip:** fast rebound should normally sit 1–2 clicks above fast compression at the same corner.

### 12.4 Slow rebound damping

| Parameter | Baseline |
|---|---|
| **Front-left slow rebound damping** | **12** |
| **Front-right slow rebound damping** | **12** |
| **Rear-left slow rebound damping** | **10** |
| **Rear-right slow rebound damping** | **10** |

- **Raise front when:** the nose lifts too fast on throttle and the car understeers on exit.
- **Lower front when:** the front feels pinned down and unresponsive in quick direction changes.
- **Raise rear when:** the rear rises too fast under braking and the car is unstable on entry.
- **Lower rear when:** the rear tyres unload and lock under braking, or the car lacks rotation on entry.
- **Pit-wall tip:** slow rebound controls how long weight **stays** on an axle. More front rebound holds the nose down longer after you release the brake.

---

## 13. Force Feedback

These settings change what the driver feels through the wheel. They do not change how the car behaves.

### 13.1 Force-feedback strength

- **What it is:** overall scale of the steering torque sent to the wheel.
- **Range / Baseline:** 0–200 % / **70 %**
- **Raise it when:** the wheel feels light and you can't sense the front tyres loading up.
- **Lower it when:** the force signal clips (goes flat) in fast corners and detail disappears; your arms tire within a stint.
- **Side effects:** above the clipping point all forces feel the same, and you lose the warning that the fronts are about to let go.
- **Pit-wall tip:** this car makes heavy steering loads at speed. Set strength so the heaviest corner on the circuit peaks just under 100 % of your wheel's output.

### 13.2 Force-feedback damping

- **What it is:** artificial resistance added to wheel movement, smoothing the signal.
- **Range / Baseline:** 0–100 % / **10 %**
- **Raise it when:** the wheel oscillates on straights or kicks violently over kerbs.
- **Lower it when:** the steering feels thick or slow and you are late catching slides.
- **Side effects:** high damping hides small grip changes and slows counter-steer.
- **Pit-wall tip:** use the lowest value that stops straight-line oscillation.

---

## 14. Symptom Finder

Adjustments are listed in the order to try them. Make one change, run three laps, then decide.

### 14.1 Understeer (front pushes wide)

| Where | Try, in order |
|---|---|
| **Corner entry, slow corners** | Lower differential coast locking → lower front slow compression damping → move brake bias rearward 0.5 % → add front toe-out |
| **Mid-corner, slow/medium corners** | Soften front anti-roll bar → stiffen rear anti-roll bar → soften front springs → add front negative camber |
| **Corner exit, on power** | Lower differential power locking → raise front slow rebound damping → stiffen rear anti-roll bar |
| **Fast corners** | Add front-wing angle → raise rear ride height (more rake) → reduce rear-wing angle |
| **Sudden, at very high speed** | Front bump stops engaging: raise front packer range or soften front bump-stop stiffness |

### 14.2 Oversteer (rear slides)

| Where | Try, in order |
|---|---|
| **Under braking / entry** | Move brake bias forward 0.5 % → raise differential coast locking → raise rear slow rebound damping → add rear toe-in |
| **Lift-off, mid-corner** | Raise differential coast locking → soften rear anti-roll bar → add rear toe-in |
| **Mid-corner, steady state** | Soften rear anti-roll bar → stiffen front anti-roll bar → soften rear springs |
| **Corner exit, on power** | Soften rear anti-roll bar → lower rear slow compression damping → adjust differential power locking (raise for one-wheel spin, lower for snap) → reduce rear negative camber |
| **Fast corners** | Add rear-wing angle → reduce front-wing angle → lower rear ride height |
| **Sudden, at very high speed** | Rear bump stops engaging: raise rear packer range or soften rear bump-stop stiffness |

### 14.3 Braking problems

| Symptom | Try |
|---|---|
| Front wheels lock | Brake bias rearward; release pedal pressure earlier as speed drops; lower front slow compression damping |
| Rear wheels lock / car spins | Brake bias forward; raise differential coast locking; downshift later |
| Car weaves under braking | Add rear toe-in; add rear-wing angle; raise rear slow rebound damping |
| Long braking distances | Check tyre temperatures; reduce front negative camber; reduce fuel if over-fuelled |

### 14.4 Traction problems

| Symptom | Try |
|---|---|
| Inside rear spins on exit | Raise differential power locking; soften rear anti-roll bar |
| Both rears spin | Lower rear tyre pressures 0.5 psi; soften rear springs; reduce rear negative camber; lengthen 2nd gear |
| Car squats and understeers | Raise rear slow compression damping; raise front slow rebound damping |

### 14.5 Kerbs and bumps

| Symptom | Try |
|---|---|
| Car launched by kerbs | Lower fast compression damping (that axle); soften anti-roll bar |
| Car bounces after kerbs | Raise fast rebound damping |
| Floor hits the track | Raise ride height (lengthen rods); stiffen springs; reduce packer range; stiffen bump stops |
| Skittish over bumps | Lower tyre pressures 0.5 psi; soften springs; lower fast compression damping |

### 14.6 Straight line

| Symptom | Try |
|---|---|
| Slow on the straight | Reduce rear-wing angle; lengthen 6th gear or final drive if on the limiter; reduce toe |
| Hitting the rev limiter | Lower sixth-gear ratio or final-drive ratio |
| Never reaching top rpm | Raise sixth-gear ratio or final-drive ratio |
| Car wanders | Reduce front toe-out; raise force-feedback damping slightly |

### 14.7 Tyre problems

| Symptom | Try |
|---|---|
| Tyres too cold | Softer compound; lower pressures; add toe; drive harder on the out-lap |
| Tyres overheating | Harder compound; raise pressures 0.5 psi; reduce camber and toe; reduce sliding |
| Inner edge too hot | Reduce negative camber |
| Outer edge too hot | Add negative camber |
| Centre too hot | Lower pressure |
| Both shoulders hot, centre cool | Raise pressure |

---

## 15. Baseline Setup Sheets

Three starting points. "Balanced" is the default baseline used throughout this manual.

| Parameter | High-Speed (low drag) | Balanced | Twisty (high downforce) |
|---|---|---|---|
| First-gear ratio | 2.846 | 2.846 | 2.920 |
| Second-gear ratio | 2.150 | 2.200 | 2.280 |
| Third-gear ratio | 1.750 | 1.800 | 1.860 |
| Fourth-gear ratio | 1.450 | 1.500 | 1.560 |
| Fifth-gear ratio | 1.240 | 1.286 | 1.340 |
| Sixth-gear ratio | 1.080 | 1.130 | 1.190 |
| Final-drive ratio | 3.700 | 3.900 | 4.100 |
| Front-wing angle | 7 | 12 | 18 |
| Rear-wing angle | 9 | 16 | 24 |
| Tyre compound | Medium | Medium | Soft |
| Front tyre pressures (FL / FR, cold) | 18.5 / 18.5 psi | 18.0 / 18.0 psi | 17.5 / 17.5 psi |
| Rear tyre pressures (RL / RR, cold) | 17.0 / 17.0 psi | 16.5 / 16.5 psi | 16.0 / 16.0 psi |
| Fuel quantity | 30 L | 30 L | 30 L |
| Front brake bias | 59 % | 58 % | 57 % |
| Front camber (FL / FR) | −2.8° / −2.8° | −3.2° / −3.2° | −3.5° / −3.5° |
| Rear camber (RL / RR) | −1.5° / −1.5° | −1.8° / −1.8° | −2.0° / −2.0° |
| Front toe (FL / FR) | −0.05° / −0.05° | −0.08° / −0.08° | −0.12° / −0.12° |
| Rear toe (RL / RR) | +0.15° / +0.15° | +0.20° / +0.20° | +0.25° / +0.25° |
| Differential power locking | 50 % | 45 % | 40 % |
| Differential coast locking | 35 % | 30 % | 25 % |
| Front anti-roll-bar stiffness | 7 | 6 | 5 |
| Rear anti-roll-bar stiffness | 4 | 4 | 5 |
| Front spring stiffness (FL / FR) | 180 / 180 N/mm | 170 / 170 N/mm | 160 / 160 N/mm |
| Rear spring stiffness (RL / RR) | 140 / 140 N/mm | 130 / 130 N/mm | 120 / 120 N/mm |
| Front rod length (FL / FR) | 12 / 12 | 14 / 14 | 16 / 16 |
| Rear rod length (RL / RR) | 20 / 20 | 24 / 24 | 28 / 28 |
| Front bump-stop stiffness (FL / FR) | 700 / 700 N/mm | 600 / 600 N/mm | 500 / 500 N/mm |
| Rear bump-stop stiffness (RL / RR) | 600 / 600 N/mm | 500 / 500 N/mm | 450 / 450 N/mm |
| Front packer range (FL / FR) | 14 / 14 mm | 16 / 16 mm | 18 / 18 mm |
| Rear packer range (RL / RR) | 28 / 28 mm | 32 / 32 mm | 36 / 36 mm |
| Front fast compression (FL / FR) | 9 / 9 | 8 / 8 | 6 / 6 |
| Rear fast compression (RL / RR) | 8 / 8 | 7 / 7 | 5 / 5 |
| Front slow compression (FL / FR) | 11 / 11 | 10 / 10 | 9 / 9 |
| Rear slow compression (RL / RR) | 9 / 9 | 8 / 8 | 7 / 7 |
| Front fast rebound (FL / FR) | 10 / 10 | 9 / 9 | 8 / 8 |
| Rear fast rebound (RL / RR) | 9 / 9 | 8 / 8 | 7 / 7 |
| Front slow rebound (FL / FR) | 13 / 13 | 12 / 12 | 11 / 11 |
| Rear slow rebound (RL / RR) | 11 / 11 | 10 / 10 | 9 / 9 |
| Force-feedback strength | 65 % | 70 % | 75 % |
| Force-feedback damping | 12 % | 10 % | 8 % |

**Wet-weather adjustments (from any sheet):** +4 front wing, +6 rear wing, raise all rod lengths 3 clicks, soften both anti-roll bars 2 steps, soften springs 20 N/mm, brake bias 2 % rearward, differential power locking −10 %, short-shift everywhere.

---

## 16. Frequently Asked Questions

**Where do I start with a new circuit?**
Load the closest baseline sheet. Set rear wing and final drive for the longest straight, then balance with front wing, then fix slow corners with anti-roll bars and differential.

**The car is fine in slow corners but understeers in fast ones. What do I change?**
Aero only: add front-wing angle. Don't touch the anti-roll bars — they would upset the slow-corner balance you already like.

**The car is fine in fast corners but oversteers out of hairpins. What do I change?**
Mechanical only: soften the rear anti-roll bar, then look at differential power locking and rear slow compression damping.

**What is the difference between power locking and coast locking?**
Power locking acts when you are on the throttle (corner exit). Coast locking acts when you are off it (corner entry and lift-off).

**What is the difference between slow and fast damping?**
Slow damping reacts to driver inputs — braking, steering, throttle. Fast damping reacts to the road — kerbs and bumps.

**Why does the car suddenly lose grip at very high speed?**
Usually the floor is touching the track or the bump stops are engaging. Raise ride height by 2 clicks or raise packer range, and check whether the problem moves.

**Should left and right settings ever be different?**
Springs, rod lengths, toe and dampers: keep them equal. Camber and tyre pressure: small differences are fine on circuits dominated by one corner direction.

**How much fuel for a race?**
Laps × consumption per lap, plus one lap of reserve. For 20 laps at 2.9 L/lap: 58 + 2.9 ≈ 61 L.

**My force feedback feels dead in fast corners.**
The signal is clipping. Lower force-feedback strength until the heaviest corner peaks just below maximum.

**How big should a single change be?**
Wings 1–2 clicks; anti-roll bars 1 step; springs 10 N/mm; dampers 2 clicks; pressures 0.5 psi; camber 0.2°; toe 0.02–0.05°; differential 5 %; brake bias 0.5 %.

---

## 17. Glossary

| Term | Meaning |
|---|---|
| **Aero balance** | Share of total downforce acting on the front axle |
| **Apex** | The innermost point of the line through a corner |
| **Bottoming** | The floor or suspension reaching the end of its travel |
| **Bump (compression)** | Suspension shortening as the wheel moves up toward the car |
| **Clipping** | Force feedback demand exceeding what the wheel can output |
| **Coast** | Off-throttle condition |
| **Mechanical grip** | Grip from tyres and suspension, independent of speed |
| **Oversteer** | Rear tyres lose grip first; the car turns more than commanded |
| **Platform** | The attitude and height of the car's floor relative to the track |
| **Rake** | Rear ride height minus front ride height |
| **Rebound** | Suspension lengthening as the wheel moves away from the car |
| **Trail-braking** | Continuing light braking after turn-in |
| **Understeer** | Front tyres lose grip first; the car turns less than commanded |

---

## 18. Appendix: Full Parameter Index

| # | Parameter | Unit | Range | Baseline | Section |
|---|---|---|---|---|---|
| 1 | First-gear ratio | ratio | 2.500–3.200 | 2.846 | 3.1 |
| 2 | Second-gear ratio | ratio | 1.950–2.500 | 2.200 | 3.2 |
| 3 | Third-gear ratio | ratio | 1.600–2.050 | 1.800 | 3.3 |
| 4 | Fourth-gear ratio | ratio | 1.350–1.700 | 1.500 | 3.4 |
| 5 | Fifth-gear ratio | ratio | 1.150–1.450 | 1.286 | 3.5 |
| 6 | Sixth-gear ratio | ratio | 1.000–1.300 | 1.130 | 3.6 |
| 7 | Final-drive ratio | ratio | 3.400–4.400 | 3.900 | 3.7 |
| 8 | Front-wing angle | clicks | 0–25 | 12 | 4.1 |
| 9 | Rear-wing angle | clicks | 0–30 | 16 | 4.2 |
| 10 | Tyre compound | — | Soft / Medium / Hard | Medium | 5.1 |
| 11 | Front-left tyre pressure | psi (cold) | 14.0–24.0 | 18.0 | 5.2 |
| 12 | Front-right tyre pressure | psi (cold) | 14.0–24.0 | 18.0 | 5.2 |
| 13 | Rear-left tyre pressure | psi (cold) | 13.0–23.0 | 16.5 | 5.2 |
| 14 | Rear-right tyre pressure | psi (cold) | 13.0–23.0 | 16.5 | 5.2 |
| 15 | Fuel quantity | L | 5–120 | 30 | 6.1 |
| 16 | Front brake bias | % | 50–70 | 58 | 7.1 |
| 17 | Front-left camber | degrees | −4.0 to −1.0 | −3.2 | 8.1 |
| 18 | Front-right camber | degrees | −4.0 to −1.0 | −3.2 | 8.1 |
| 19 | Rear-left camber | degrees | −3.0 to −0.5 | −1.8 | 8.1 |
| 20 | Rear-right camber | degrees | −3.0 to −0.5 | −1.8 | 8.1 |
| 21 | Front-left toe | degrees | −0.30 to +0.30 | −0.08 | 8.2 |
| 22 | Front-right toe | degrees | −0.30 to +0.30 | −0.08 | 8.2 |
| 23 | Rear-left toe | degrees | 0.00 to +0.50 | +0.20 | 8.2 |
| 24 | Rear-right toe | degrees | 0.00 to +0.50 | +0.20 | 8.2 |
| 25 | Differential power locking | % | 0–100 | 45 | 9.1 |
| 26 | Differential coast locking | % | 0–100 | 30 | 9.2 |
| 27 | Front anti-roll-bar stiffness | step | 1–11 | 6 | 10.1 |
| 28 | Rear anti-roll-bar stiffness | step | 1–11 | 4 | 10.2 |
| 29 | Front-left spring stiffness | N/mm | 120–220 | 170 | 11.1 |
| 30 | Front-right spring stiffness | N/mm | 120–220 | 170 | 11.1 |
| 31 | Rear-left spring stiffness | N/mm | 90–180 | 130 | 11.1 |
| 32 | Rear-right spring stiffness | N/mm | 90–180 | 130 | 11.1 |
| 33 | Front-left suspension rod length | clicks | 0–40 | 14 | 11.2 |
| 34 | Front-right suspension rod length | clicks | 0–40 | 14 | 11.2 |
| 35 | Rear-left suspension rod length | clicks | 0–40 | 24 | 11.2 |
| 36 | Rear-right suspension rod length | clicks | 0–40 | 24 | 11.2 |
| 37 | Front-left bump-stop stiffness | N/mm | 200–1200 | 600 | 11.3 |
| 38 | Front-right bump-stop stiffness | N/mm | 200–1200 | 600 | 11.3 |
| 39 | Rear-left bump-stop stiffness | N/mm | 200–1200 | 500 | 11.3 |
| 40 | Rear-right bump-stop stiffness | N/mm | 200–1200 | 500 | 11.3 |
| 41 | Front-left packer range | mm | 0–40 | 16 | 11.4 |
| 42 | Front-right packer range | mm | 0–40 | 16 | 11.4 |
| 43 | Rear-left packer range | mm | 0–60 | 32 | 11.4 |
| 44 | Rear-right packer range | mm | 0–60 | 32 | 11.4 |
| 45 | Front-left fast compression damping | clicks | 0–20 | 8 | 12.1 |
| 46 | Front-right fast compression damping | clicks | 0–20 | 8 | 12.1 |
| 47 | Rear-left fast compression damping | clicks | 0–20 | 7 | 12.1 |
| 48 | Rear-right fast compression damping | clicks | 0–20 | 7 | 12.1 |
| 49 | Front-left slow compression damping | clicks | 0–20 | 10 | 12.2 |
| 50 | Front-right slow compression damping | clicks | 0–20 | 10 | 12.2 |
| 51 | Rear-left slow compression damping | clicks | 0–20 | 8 | 12.2 |
| 52 | Rear-right slow compression damping | clicks | 0–20 | 8 | 12.2 |
| 53 | Front-left fast rebound damping | clicks | 0–20 | 9 | 12.3 |
| 54 | Front-right fast rebound damping | clicks | 0–20 | 9 | 12.3 |
| 55 | Rear-left fast rebound damping | clicks | 0–20 | 8 | 12.3 |
| 56 | Rear-right fast rebound damping | clicks | 0–20 | 8 | 12.3 |
| 57 | Front-left slow rebound damping | clicks | 0–20 | 12 | 12.4 |
| 58 | Front-right slow rebound damping | clicks | 0–20 | 12 | 12.4 |
| 59 | Rear-left slow rebound damping | clicks | 0–20 | 10 | 12.4 |
| 60 | Rear-right slow rebound damping | clicks | 0–20 | 10 | 12.4 |
| 61 | Force-feedback strength | % | 0–200 | 70 | 13.1 |
| 62 | Force-feedback damping | % | 0–100 | 10 | 13.2 |

---

*End of manual — EXOS-125-S1-DM Rev 1.0*
