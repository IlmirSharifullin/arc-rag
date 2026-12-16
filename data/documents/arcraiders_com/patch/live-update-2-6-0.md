---
doc_id: "patch:live-update-2-6-0"
source: "arcraiders.com"
format: "html"
parser: "beautifulsoup"
title: "Live Update 2.6.0"
entity_id: "patch:2.6.0"
entity_type: "patch"
url: "https://arcraiders.com/news/live-update-2-6-0"
fetched_at: "2026-12-15T23:15:06+00:00"
updated_at: "2026-11-17"
published_at: "2026-11-17"
patch_version: "2.6.0"
patch_version_inferred: false
related: ["arc:frigate", "arc:hydra", "arc:tick", "arc:turbine", "item:candleberries", "item:dockmasters_detector", "item:mountaineers_detector", "item:snap_hook", "map:buried_city", "map:dam_battlegrounds", "map:riven_tides", "map:stella_montis", "quest:topside", "quest:when_everything_falls"]
content_hash: "3af6a0ebed1c3283aebec65166dfe5c030a08109"
---

# Live Update 2.6.0

Eyes up, Raiders! We’ve got Live Update 2.6.0 coming your way right now. It’s bringing a flurry of fixes and improvements, which you can see below. Additionally, there’s a new Stencil set available to spruce up your hard-earned weapons.

As the days get colder and snow settles in, Cold Snap is back! We’re also putting the finishing touches on a new project, arriving next week.

## Content and Bug Fixes

## Animation

- Fixed an issue where being latched by a Tick while depositing a Fuel Cell could break animations and prevent interactions such as breaching or using weapons.

## Audio

- Improved proximity chat reliability on Steam Deck.

- Softened the Gondola Transceiver alarm for Ballistic Gondola calls to be less jarring.

## Customization

- Fixed an issue where the Scorta Helmet toggle 'On' failed to unlock after obtaining Wildcard II rank.

## Gameplay

- Fixed an issue where the player could appear invisible if they entered then quickly exited the Gondola.

- Fixed an issue where the Road Warrior skill could not recycle Weapon Amplification Modules or Candleberries during raids.

- Fixed an issue where vaulting also drained jump-stamina, and the “Vaults on Vaults on Vaults” skill no longer drains any stamina.

- Fixed an issue that could cause players to appear invisible during a round.

- Fixed an issue where starting a knockout on a downed Raider could move you and push you through walls. You now remain in place during the knockout animation.

- Fixed a bug where enemies could knockout a player immediately after they were revived with a defibrillator; being revived now properly prevents knockouts.

- The Hydra will now only aim some of its weapons against Lure Grenades. It will still target players while also firing some guns at the lure.

## Items

- When activating many Firework Boxes at the same time, instead of some boxes fizzling out, they now delay shooting their rockets. This means that, if you’re trying to create firework shows, their duration can be extended by activating more Firework Boxes.

- Updated Snap Hook description to reflect the correct range of 18m (previously stated as 20m).

- Fixed an issue where a thrown Grapple Hook line could persist after being downed; the hook now cancels correctly mid flight if you are blocked from firing or when you go down.

- Fixed an issue that caused players to be thrown into the air when the Grapple Hook cable collided with another object before reaching its destination.

## Map

General

- We have removed the Beachcombing Minor Map Condition from Riven Tides, and expanded the mechanic to all maps:

- You can now use the Dockmaster's Detector to find buried items on all maps, except for Pendola Pass. In order to find buried items on Pendola Pass, you will still need to use the Mountaineer's Detector.

- You can now use the Dockmaster's Detector to find buried items on all maps, except for Pendola Pass.

- In order to find buried items on Pendola Pass, you will still need to use the Mountaineer's Detector.

- Fixed various collision issues around Pendola Pass, Spaceport and Riven Tides.

- Fixed an issue where the Access Capacitor rack and dropped batteries could sometimes lack an interaction prompt, preventing pickup—these can now be interacted with correctly.

- Reintroduced Cold Snap to the Major Map Condition rotation!

Pendola Pass

- Fixed an issue where you could not shoot through the windows in the railyard.

- Closed a gap in the world where players could fall in behind a cliff and get stuck inside on Pendola Pass.

- Additional fixes to surfaces and collisions inside the Emperor.

Spaceport

- Refined lighting and atmosphere on Spaceport to improve visibility when looking from interiors to exteriors, reduce harsh contrast, enrich overall color tone, and speed up exposure adaptation for clearer readability.

Buried City

- Improved lighting and exposure on Buried City to enhance visibility in dark interiors and when looking from indoors to outdoors; reduced extreme contrast and cloud shadowing, with a more natural color tone and subtle bloom adjustments.

Stella Montis

- Additional improvements to collision around the Seed Vault Airshaft in order to prevent players from glitching their way inside.

## Quests

- Fixed an issue that could cause certain quests to soft lock if the required quest item was lost.

## UI

- Resolved an issue where a short press could leave the Ping Wheel stuck open, preventing player input.

- You can now drop items by dragging them outside of your inventory, no longer requiring you to drag them to a designated area.

- Fixed an issue where LB/RB bumpers wouldn’t change tabs in the Inventory while at the Outpost; button prompts now match and bumper navigation works as expected.

- Fixed an issue where the Repair button could become unresponsive when opened from the Inspect screen for damaged weapons.

- Fixed an issue where returning to the Level tab on the End of Round screen could show your previous level instead of the level you just earned.

- Fixed an issue where Mouse 4 and Mouse 5 thumb button icons appeared reversed after reassigning keybinds.

- If a weapon that is given as a reward comes with a stencil applied, the icon now correctly displays that stencil.

- Fixed an issue where looting with a gamepad could cause the selected item to disappear if you were interrupted (e.g., by a Tick). Also resolved a case where splitting an item into the same slot could delete the stack.

- Fixed an issue where some furniture slots in the Outpost could not be selected from certain camera angles or when overlapping with other stations; selection boxes now better match the items.

- Fixed an issue where the “skill point available” indicator could remain visible after spending all Skill Points.

- Adjusted several furniture slots in the Outpost to prevent objects clipping into walls and to reduce camera issues when accessing Scrappy nearby.

- Added the option to track resources for Project steps from any page, including when previewing steps.

- Fixed a niche situation where the Outpost could not be completely upgraded. The Outpost can now be correctly upgraded to Level 4.

Reward Pass

- The Reward Pass screen now cycles between multiple background images to preview pass content.

Store

- Added the Show/Hide Tooltip prompt when browsing bundles with multiple color variants in the Store using a gamepad.

Trials

- Fixed an issue where the stars-earned pop-up in Trials would not appear when scoring above your personal best; it now displays correctly.

Codex

- Added a “Times Revived By A Stranger” stat to the Codex player stats page.

## Weapons

- Reduced the weight of the Stiletto from 7 to 6.

- Fixed an issue where the crosshair sometimes failed to indicate that a shot is not being blocked anymore while moving sideways aiming at an ARC.

- Fixed an issue where aiming down sights with scoped weapons could shift aim sideways; aim now stays aligned with the crosshair when entering and exiting ADS.

## Known Issues

- Calling a supply drop from the Deep-Space Telescope in Pendola Pass might cause it to land out of bounds.

- The key room in the Cielo Sereno Observatory may occasionally remain closed after using a key on the ARC Frigate Map Condition.

- When vaulting on an ARC Reclaimer, the player can be mistakenly pushed off.

- Players can sometimes be stuck inside the ARC Turbine when it takes off from the ground if they are up against it.

- On Dam Battlegrounds, landing on a tree near the Water Treatment Control building can cause the player to get stuck.

- Repeatedly pressing the Right Mouse Button after throwing a throwable item prevents the character from drawing their weapon for a few seconds.

- For some players, When Everything Falls cannot be properly completed as taking a photo of the Launch Towers does not register correctly.

See you Topside, The ARC Raiders Team
