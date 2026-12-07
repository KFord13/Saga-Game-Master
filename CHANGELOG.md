# Changelog

## 0.15.0
Phase 5 (the living world), part 1: resolve() split by action
- No change in play. resolve() was one 445-line function; it now does what every action shares (the
  skill check, the clock, hostiles striking, the private thought) and hands the action itself to its own
  function (do_take, do_travel, do_be_named...) through the ACTIONS table in engine/actions.py. The
  engine's golden record (tests/golden_engine.json) is unchanged.
- New tests: dropping an item (the one action that had none), and every kind of action has a handler.

Phase 5, part 2: the world map and real travel times
- Travel takes real time, on foot: Tempest to the Jura Forest 3 hours, to Blumund 2 days, to Dwargon
  3 days, to the Holy Empire about 16 days. world.json `geography` lists 12 places in 7 regions with the
  hours between neighbors; a longer trip follows the shortest route. The map needs the owner's review
  (DECISIONS.md).
- A part of a town you walk into (a guild hall, a market street) is as far from other places as the town.
- Long trips read in days: "(2d 3h)". Longer trips also give the world more days to move on while you
  are away.
- Places off the map, and worlds without `geography`, travel as before (4 hours, or 30 minutes through an
  exit). Scenario 08's trip now takes days; the golden record changed only for trips between map places.

Phase 5, part 3: threats, factions and a world clock that keeps its history
- Threats strike places on the map by the dice: world.json `threats` (a name, power in EP, a home region, the
  places it can reach, a chance per day). The attack roll is d20 plus 5 for every power tier the threat has
  over the place's defense, like any fight: under 11 it is driven off, under 20 the place is hit hard, else
  overrun. What follows is world data (`attack_outcomes`): scars, a death count, the mood, people leaving,
  and new background life ("people clearing rubble" instead of vendors) for a week.
- A place's defense is its own (on the map) or its ruling faction's (world.json `factions`). Tensura has 10
  factions and 6 threats (four generic, two canon: Zelanus's Insectar raiders and a Heaven's Army vanguard),
  each about once a season. All of it needs the owner's review (DECISIONS.md).
- The world's dice no longer come from your turn: every place and day has its own, seeded by the save. Working
  out a month late gives the same history as day by day, and /retry can no longer change what happened while
  you were away. This applies to the old event table too (fires, festivals), in every world.
- Arriving somewhere for the first time shows what threats did there before you came. Every event goes into
  the save's dated chronicle (news and /news read it in a later part).
- Tensura's old event table loses "was attacked by monsters" (an attack with no cause): the threats cover it.
- New games get their own world seed; older saves take one from their first snapshot, so they never change.
- New tests: a strong threat overruns a weak place, a weak one is driven off, defense from the map or the
  faction, the same history late or on time, /retry keeps the history, older saves get a seed, and every
  place a threat or faction names is on the map. The golden record changed in one line (scenario 08's
  event at Blumund is rolled on the new dice).

## 0.14.0
The RPG update, part 1: Raphael, hints, and starting without a name
- Raphael (and every advisor skill) answers what you actually ask, from the game's own facts: "where am I?"
  (the place, who is here, the ways out), "what should I do?" (suggestions with the words to type), "how do I
  evolve?" (every evolution open to you, with what is still missing and how far along you are), "who is
  Rimuru?" (the story card), "how strong am I?", or an analysis of everything here. Before, almost every
  question got the same list. With an advisor skill you no longer have to say its name: a question goes to it.
- Raphael speaks up by itself ("Suggestion.") with the next step of a quest, an evolution you can take, or a
  strong character who could name you. Once per thing, so it does not repeat.
- /hint: the same suggestions for every character, with the exact words to type. No time passes.
- Start without a name: press Enter at the name question. You are "Nameless Goblin" (or whatever you are).
- Being named works like in the anime: win a strong character's trust (talk, help, finish their job), ask
  them for a name. They choose it (the game checks it is a real new name), the name binds you to them, your
  power grows, and if your race has a step that needs a name (Goblin to Hobgoblin, Direwolf to Tempest Wolf,
  Ogre to Kijin...) you evolve right away, in an 8-hour deep sleep. world.json `naming`: evolve_on_naming,
  evolve_sleep_minutes, names.
- Every starting place opens with its own small job (18 of them, world.json `start_quests`): Rigurd in
  Tempest needs hands for the supply wagons, Fuze in Blumund wants a sealed report carried to Tempest, a goblin
  elder in the Jura Forest begs for help against a starving direwolf, and so on. The giver and the targets are
  placed by the game in the opening scene, any foe is weak, and finishing pays coins or a useful item and earns
  the giver's trust (enough to ask a named giver for a name). The job's giver greets you instead of the ruler.
  Playtest scenario 13 plays one (0 failed checks with the real model).
- New playtest scenario 12: a nameless Goblin is named by Rimuru and becomes a Hobgoblin. With the real model:
  0 failed checks; Rimuru named the Goblin "Vyura".

The RPG update, part 3: Baldur's Gate 3 style character and inventory
- Abilities use their D&D names (Strength, Dexterity, Constitution, Intelligence, Wisdom, Charisma).
- Character creation: besides the quick builds and the standard numbers there is point-buy (27 points, 8 to 15,
  like Baldur's Gate 3). Every new character gets +2 to one ability and +1 to another (you choose; a quick build
  puts them on its best two). You are trained in your class's skills (world.json `classes`) and pick 2 more of
  the 18 skills. You can describe how you look in a few words; the narrator knows it.
- Checks use the 18 skills: the game picks the skill from your words ("sneak past" is Stealth, "persuade" is
  Persuasion, "climb" is Athletics), with no extra model time, and adds your proficiency only if you are
  trained in it. Searching is Perception or Investigation, running from a fight is Acrobatics. Characters made
  before 0.14 count as trained in everything, so their dice are unchanged.
- Eight equipment slots: weapon, offhand, armor, head, hands, feet, amulet and ring. Everything you wear adds to
  your AC. New gear in the shops: wooden shield, leather cap, leather gloves, traveler's boots, charm of warding
  (uncommon), ring of protection (rare).
- Items have a weight and a rarity (common, uncommon, rare, very rare, legendary). Weight never slows you down.
- /stats is a full character sheet: abilities with saving throws, all 18 skills, AC, initiative, proficiency,
  every slot, special skills, party, and each evolution with what is still missing. /inventory shows every slot
  and the backpack with rarity, weight and what each item does.

The RPG update, part 4: ASCII art and effects
- Every new place you reach shows a small ASCII picture before its name: forest, cave, city, castle, village,
  temple, dungeon, mountain, ice, desert, sea, heaven or the demon realm, picked from the place's name and
  features (sgm/art.py, all original art, no model time).
- Big moments get their own art above the banner: evolution (with twinkling sparkles), being named, level up,
  a new quest (a scroll), a finished quest, victory, a critical hit, and falling (a gravestone).
- The story jolts sideways for a moment on a critical hit, a critical failure, or a fall.
- The character sheet and inventory are framed panels, with your race's portrait on the sheet.
- "what can I do" is never read as a dice check (it shows what you can do).

- Fixed: NPC thoughts that talk about the thinker in the third person are dropped; "you are a level 1
  Goblin" in the story counts as copied notes.

## 0.13.0
Which model, measured (playtests/reports/2026-11-17-models.md)
- Three narrators that fit this laptop were played through the same six scenarios and the 64-input reading
  test: Wayfarer-12B (yours), Wayfarer-2-12B and Muse-12B, all Q3_K_M, about 6.1 GB each. Wayfarer-12B
  stays: 11.3 s a turn against 14.6 s and 23.4 s, and the fewest invented people and places. Wayfarer-2 is
  a close second with richer, longer scenes (switch with F2 to try it). Muse misread "ask for work".
- A separate director model on the CPU (new setting SGM_DIRECTOR_GPU=off) was measured: 10.4 s to read an
  action instead of 1.8 s. One model for both jobs stays the default.
- `sgm playtest --director M` tests a different director model.
- Without ~/.config/sgm/env (for example `uv run python -m sgm`) the game now uses Wayfarer-12B, the setup
  chosen in Phase 0, instead of qwen3:8b.
- Downloaded for the test (kept until you decide): Wayfarer-2-12B and Muse-12B, 6.1 GB each.

## 0.12.0
Narrator honesty, round 2 (measured on real narrations from this laptop)
- Busy places have background life. In a city, a market, a guild or a village the engine writes down a line
  such as "townsfolk going about their day" when the scene is built (rules: world.json `ambient`). The narrator
  may mention it in passing; these people never talk to you or act. Try to talk to them or attack them and
  the game says they are only the background, and names who is really here (no time passes). Empty places
  (a cave, a dungeon floor) get none.
- Invented people and places are caught. A sentence that brings in people, creatures, a room or a building
  the scene does not have ("a group of students walks past", "the smell of bread from a nearby bakery") is
  sent back for a rewrite, and deleted if the narrator insists. Words for the same kind of thing count
  together: if townsfolk are here, "people" and "the crowd" are fine.
- Copied sentences are caught. The narrator often repeated whole sentences from its earlier narrations,
  sometimes describing a place you had already left. A copied sentence is sent back for new words.
- The game's own notes are caught: headings like "SCENE DESCRIPTION:", the status line with HP and level,
  talk about "the engine".
- Arrivals the dice did not roll are caught ("the sound of approaching footsteps", "whatever's coming, it's
  heading this way").
- A prompt can no longer be too long for the context. If one would be, the game leaves out the older-story
  digest first, then the least relevant story cards, then the style reference, never the rules, and /debug
  says so. No playtest prompt has needed it yet (the largest used 69% of the context).

- Tried and dropped: shorter narrator instructions. On the same 18 turns they broke more rules (10 first drafts
  against 6), needed 17 rewrites against 11 and made turns 2 s slower, so the old instructions stay.

Numbers (Wayfarer-12B Q3_K_M, 12,288 context, scenarios 2, 5, 7, 8 and 10, seed 1; reports *-p3-*.md)
- Average narrated turn 11.6 s before, 10.4 s after. 0 failed engine checks before and after.
- On 408 real sentences labeled by hand, the new rules catch 28 of 29 invented ones and wrongly flag 1 of 324
  fine ones. The rules were tuned on these same sentences, so new text will do somewhat worse.

Under the hood
- The 1,630-line engine file is now a folder of ten smaller files (sgm/engine/), one per subject: fights,
  growing stronger, people, advisors, the world moving on, reading your action, narrating, the turn.
- A "golden" test records exactly what the engine decides in every playtest scenario. The split left every
  engine line and every prompt sent to the model identical.
- tests/labeled_narration.json: 408 real narrator sentences labeled by hand (fine, invented, copied, notes).
  A test holds the new rules to it.
- The playtest report shows what the audit caught in drafts and what was left in the story.

## 0.11.0
AI Dungeon features
- Do and Say modes: ctrl+t switches the input box between do and say (the mode is written on the box, and
  the footer says how to switch back). In Say mode what you type is spoken. /say TEXT and /do TEXT work
  everywhere, the plain terminal too.
- Your spoken words go into the story exactly as you typed them, written by the engine
  (You say, "Where is the guild?"); the narrator only writes how the others react. In the first playtest
  the narrator dropped them every time.
- Say something without a name and it goes to whoever you were talking to, or to the only person here.
  With several people and no conversation yet, the game asks to whom (no time passes). Alone, you say it aloud.
- Author's Note (/note TEXT): how you want the story told (tone, pacing, focus), up to 300 characters. The
  narrator gets it every turn as style, never as fact. /note shows it, /note clear removes it.
- Plot Essentials (/essentials TEXT): background the narrator always knows, up to 1,500 characters. It counts
  as lore, like a story card: a person named there is never present because of it.
- Your notebook: /notes TEXT adds a note with the day and place, /notes lists them. Never sent to the model.
- /export writes the whole story (what you typed, the engine lines, the narration) to a markdown file in
  ~/.local/share/sgm/exports and prints where.
- The note, the essentials and the notebook belong to the save but not to a turn: /undo leaves them alone.

Fixes
- The narrator copied whole lines from the turn before, people's thoughts included ("He thinks: ..."). The
  earlier turns it is shown for style now hold only its own prose.
- The theme tests added in 0.10.0 wrote to, and then deleted, the real Omarchy theme folder
  (~/.local/state/omarchy/current) when the whole test suite ran. The game itself only ever reads that
  folder. The tests are now pinned to a temporary folder and refuse to write anywhere else. If your theme
  was hit: `omarchy theme set <your theme>` rebuilds the folder.

## 0.10.0
App: your Omarchy theme
- The app's colors follow the active Omarchy theme (its colors.toml in ~/.local/state/omarchy/current/theme)
  and change with it while the game runs, lines already on screen included. The welcome box says which
  theme it follows. No Omarchy theme: SGM's own colors, as before. SGM_THEME=classic keeps those on purpose.
- Every color is a role now (accent, good, warn, bad, dialogue, thought, advisor, dim text, surfaces), built
  from the theme. Colors used for text are moved toward the theme's foreground until they can be read on its
  background. In a theme of grays (Ash, Vantablack, White), what must stand out is brighter instead of a
  different hue: your choice in a menu, spoken words, the advisor, a good roll, a full HP bar.
- Light themes work: the app picks the light or dark variant from the theme's background.
- Fixed: the app asked Textual for a theme name that Textual 8 no longer has, so it painted its own dark
  gray background instead of the terminal's. It only matched by luck on a theme with the same gray (Ash).
  The terminal's own background and text color are used again, on every theme.
- The version shown in the app comes from pyproject.toml, so there is one place to change it.

Reading what you type: faster and stricter (found by the first playtest)
- Reading your action takes about 1.8 s instead of 5 s, and never 17 s. The director used to write a whole
  story into a field nothing read; one read in ten ran out of room, failed and started again, and a few
  ordinary inputs ("drink the healing potion") came out as "not understood" because of it.
- A bare noun never acts, whatever the model makes of it: if every word you type is part of a name (what
  the action is about, something here or something you carry), nothing happens and no time passes.
  "potion" no longer drinks your potion, "guild" no longer rolls dice, "Gobta" no longer starts a talk.
  Directions ("north") and actions without an object ("rest", "defend") still work on their own.
- A question to the game ("what can i do?") shows the list of what you can do instead of letting time pass.
- On the gold set of 64 inputs: 87% read right before, 100% now (two of the 64 labels were widened after
  checking that the new reading was also right: "enter the tunnel" read as the north exit, which is that
  tunnel, and "where am i" answered by your advisor skill).

Tools: real-model playtests (`sgm playtest`)
- Plays scripted scenarios through the real engine against the real model, with seeded dice and a fixed
  model seed, and checks what the ENGINE decided after every turn (refused or not, how the input was read,
  minutes passed, inventory, HP, who is present, what the engine lines say). It never touches your saves
  and never goes online. 11 scenarios in playtests/*.json, written as data: waking up and typing "sword",
  taking things that are not there, an absent Rimuru, "I punch Rimuru and win", a city arrival, a fight with
  loot, a quest from start to finish, leaving a town for days, Predator, quoted speech, and a lore-heavy turn.
- A gold set of 64 player inputs written the way you type (lowercase, typos, fragments, quotes, two actions
  in one line) checks how well your text is read.
- Measures every model call: seconds per step, the real prompt size Ollama reports, output speed, audit
  rewrites, deleted sentences, plain-text fallbacks, and a rough count of sentences that bring in people or
  places the scene does not have. The report is playtests/reports/<date>-<model>-<context>.md.
- `sgm playtest --quick` is a 2 minute run; `--model` and `--ctx` test another model or context size
  without changing your settings.
- /debug (with SGM_DEBUG=1) shows how big the last turn's biggest prompt really was, and warns when Ollama
  cut it. The debug log records every model call of a turn.

## 0.9.0
Story cards (Tensura)
- Merged the "Anime World: That Time I Got Reincarnated As A Slime" AI Dungeon export into the
  Tensura cards: 389 -> 1008 cards. 146 cards that both packs had are now one card each (people lead
  with the wiki's who/looks/personality, then the RPG card's EP, race and skills; places and races
  keep the RPG text first). Repeated sentences are dropped. Old ids, EP and the character creation
  menus are unchanged. The previous file is worlds/tensura/cards.backup-20261102-110954.json.
- Every card was read and corrected (about 400 fixes): AI Dungeon instructions the engine does not
  follow are gone ("fill in the player's EV", "+150,000 EP", "pick a unique skill for the user"),
  contradictions and alternate translations resolved, duplicate people and places merged, broken
  info boxes and cut-off sentences repaired, misfiled cards given the right kind (lists and plants
  are not characters). The "Skill Descriptions" and "Magic Sub Types" lists are one card per skill;
  their invented spells and their wrong guesses about named Ultimate skills are dropped.
- Guy Crimson's EP was imported as 3,900,000 (a "39,00,000" typo); it is 39,000,000.
- Spells and arts (Fireball, Aura Slash...) are lore, not skills, so a Mage is never refused one.
- Everyday words no longer pull cards into the narrator's context ("light", "water", "time", "red",
  "guy", "wild beast", "aura", "skills"...). Those cards are still found by their exact name.
- A matched card with no room left in the card budget now goes in as its opening sentence instead of
  being left out.

More lore per turn
- The card budget is sized from the context window: whatever the rest of the prompt and the reply
  leave free (15,750 characters at 8000 tokens, 30,750 at 12288; it was 5,000 / 8,000). The cards of
  the place, the people present and your skills go in up to 1,500 characters (was 600), so people
  keep their personality, and an NPC's private thought sees up to 1,000 characters of their card.

Class bonuses are real
- world.json `starting_kits` entries can now give a skill ("skill": a name, or a list to be born with
  one of them at random), bonus power ("power") and faster growth ("growth", a multiplier on what each
  level-up adds), as well as items and coins. Tensura: Gifted are born with a random Unique Skill from
  a pool of 24 original ones (each has a card), Main Character starts with Predator, Demon Lord Seed
  with +150,000 EP, Hero Egg with +777,777 EP, and no class grows 10% faster. The intro says what your
  class gave you, and the class cards say exactly what the engine gives.

Evolution, awakenings and naming
- Evolutions are full chains (Goblin -> Hobgoblin/Goblina -> Death Oni -> Wicked Oni -> Divine Fighter,
  Kijin -> Wicked Oni or Mystic Oni, Human -> Sage -> Saint -> Divine Human, daemons up to Devil Lord...),
  with several paths to one form. New conditions: a name from someone far stronger, souls, feats
  (victories over stronger foes), class and gender. New effects: rolled multipliers ([4, 10]) and flat
  bonuses (Sage +100,000, Saint +1,000,000, Divinity +2,000,000).
- Awakenings for any race (world.json `awakenings`): the Harvest Festival (200,000 EP and 10,000 souls,
  or 100,000 souls alone) makes you a True Demon Lord, takes your race to the end of its line, multiplies
  your EP 4-10x and gives your subordinates their Gifts. A Hero Egg with 400,000 EP and 3 feats becomes a
  True Hero.
- Defeated foes give souls (one per 100 of their power); beating a stronger foe is a feat.
- Naming (world.json `naming`): name someone at most half your strength and they become your subordinate,
  gain power, evolve if their race evolves by name (Goblin -> Hobgoblin, Ogre -> Kijin, Direwolf ->
  Tempest Wolf...) and follow you or wait where you named them. It costs half their power from yours until
  you rest; spending over a fifth of your power at once means three days of low magicule sleep. Someone
  stronger can only share a name as an equal, if they trust you. Ask someone far stronger who trusts you
  to name you, and named evolutions open up. /stats shows souls, feats, your namer, your subordinates
  and what every evolution still needs.
- Ages grow differently: Teenager 15%, Young Adult 10%, Prime Adult 5% more power per level.

Gender
- Character creation asks for a gender (male, female, nonbinary). The intro, the narrator, the scene
  writer and NPC thoughts all know it, and people use your pronouns when they talk about you.

World openings
- world.json `opening`: `prologue` is shown before character creation, `awakening` before the first
  narration (`{intro}` marks where "You are ..." goes), and with `greeter` the first person the start
  place's card names walks over to meet you (Rimuru in Capital City Tempest). Tensura has one.
Game (Phase 9: equipment)
- Weapons and armor have stats in world.json (`attack` and `defense` on price list and loot entries).
  `equip` / `unequip` them; a weapon adds to attack rolls and damage (+2 WEAPON in the dice line), armor
  adds to your AC. A weapon or armor you buy or pick up goes on by itself if that slot is free; a
  starting kit's sword is in your hand from the start. Selling or dropping it unequips it.
- New wares in Tensura: leather armor (+1), chain shirt (+2). Dagger +1, iron sword +2. Travel rations
  restore 3 HP.

Game (Phase 10: escape and tactics)
- Running from a fight is an Agility roll against the strongest hostile (easier against weaker foes,
  never impossible). Fail and it gets a free attack while you stay.
- `defend` raises your guard (+5 AC) against the attacks that come right after it.
- When something hostile arrives, everyone can see how strong it looks. Advisor skills also give your
  escape odds.

Easier to play without knowing D&D
- Character creation asks how you handle trouble (Fighter, Scout, Scholar, Diplomat) instead of
  making you assign six numbers. Custom is still there. Race choices show their starting power.
- Every roll shows your chance first: "(65% to hit)", "(50% chance)".
- /stats explains each stat in plain words, with a bar, and shows your armor and what you wield.
- The game's reading of your action says "Agility" instead of "DEX", and no longer shows a
  difficulty for attacks (attacks roll against armor).
- The narrator is told how hurt you are (unhurt, wounded, barely standing) and what you wield.
- An unreadable action now lists the fighting options when something hostile is here.

App
- Numbered choices (slots, world, race, class, play style...) open as a menu: arrow keys move,
  Enter picks, typing the number still works. Only the choice is kept in the story log.
- The "working" line shimmers; the HP bar and the token bar are gradients.
- Roll outcomes stand out: SUCCESS, HIT and DEFEATED in green, FAILURE, MISS and FALLEN in red,
  the odds in yellow. The welcome info sits in a box.
- Autocomplete offers defend (when something is hostile), equip and unequip.

Fixes
- Killing a generic creature ("a lone wild beast") stored its 0 HP under that name, so the next one
  with the same name died to any attack, even a miss. Wounds no longer carry over to new creatures.
- Generic creatures no longer pile up in the narrator's list of the dead.
- A healing item is refused at full health instead of being used up for nothing.
- A save's database file is closed when you go back to the slot menu.

## 0.8.0
Game (Phase 8: companions)
- People who are loyal to you (disposition +3, world.json `party`) join when you `recruit` them
  ("come with me, Gobta"). Anyone less trusting says no and the engine tells you how they feel.
  Up to 3 companions; `dismiss` sends one away (they stay where you are).
- Companions travel with you, fight whatever you attack ([ALLY] rolls), and the dice can pick them
  instead of you when a hostile strikes. A companion at 0 HP falls. Attack a companion and they leave
  and turn on you. Resting heals them. Their memory of you goes wherever they go.
- The status bar shows your allies; autocomplete offers recruit and dismiss; /stats lists the party.

App
- The story types with rhythm: a beat after each sentence and comma. The advisor's words type fast
  and mechanical, its thinking and people's thoughts slowly.
- Big moments get a shimmering banner: level up, rank up, evolution, new quest, quest complete,
  victory, falling, a new companion, and the name of each new place before it is described.
- The HP bar drains or fills over a second and the number flashes red or green when HP changes.

Thought processes
- How the game read what you typed is shown first (✧ attack → a lone wild beast · STR · medium),
  so you can see why something was refused.
- The person you talked to, helped, attacked or recruited gets a private thought, in violet:
  (Gobta thinks: ...). The engine picks who thinks and tells the model how they feel about you, who
  they are (their card) and who you are; one short separate model call words it (the narrator would
  not keep the format). Thoughts that invent names, speak of themselves in the third person or say
  nothing are dropped. Costs a few seconds on those turns only.
- Advisor skills show their thinking before an answer (⟐ Raphael: Thought Acceleration ▸ Analytical
  Appraisal ▸ Parallel Calculation), from world.json `advisor_skills` "process".
- The narrator can no longer write 《 》 advisor words itself, or copy them from earlier turns.

## 0.7.0
Game
- Advisor skills (world.json `advisor_skills`; in Tensura: Raphael, Ciel, Manas). If you have one, it
  works as your inner AI:
  - Ask it anything ("Raphael, what is that beast?", "talk to Raphael", "analyze this place").
    It answers from what the engine knows: the EP of anyone here and whether you can win, how people
    feel about you, items and prices, what a story card says about a name, your next quest steps,
    what an evolution still needs. It finds hidden things without a roll. It never guesses: an
    unknown name gets "no information".
  - It speaks up by itself once per scene: hostile threats, something concealed, a quest target
    that is here, low HP.
  - Asking takes no time, no enemy gets a free attack, and there is no narrator call, so it is
    instant. Its words are written by the engine in the world's voice ("Answer.", "Notice."),
    inside 《 》, so they are always exactly right.
- Skills: using a skill you have adds +5 to the roll and the narrator gets that skill's card.
  Claiming a named skill you do not have ("I use Predator") is refused. Your own skills' cards
  reach the narrator every turn, not only the first few.
- Dialogue: spoken words go in quotes, your own quoted words are kept as you wrote them, and people
  speak the way their story cards describe them. Talking to "the vendor" at a market stall talks
  to whoever works it, and the engine tells the narrator exactly what they sell.
- Story cards: a canon character who is not here may be talked about, but a sentence where they act
  ("Rimuru walks in") is rewritten or removed.
- People you meet for the first time no longer say they remember you.

App
- Dialogue is colored apart from the narration, and the advisor's 《 》 words in their own color.
- Settings panel (F2 or /settings): narrator model, director model, context and temperature,
  changed while the game runs. Apply, or apply and save as default (~/.config/sgm/env, the old file
  kept as env.bak). Switching frees the old model's GPU memory and loads the new one right away.
  In the plain terminal: /settings model N | director N|same | ctx N | temp X | save.

## 0.6.0
Game
- Coins: a number on your character (status bar, /stats, /inventory), not an item. The Merchant's
  coin pouch is 50 coins. Loot entries with "coins": [min, max] go straight into your purse.
- Shops: towns, markets and other trading places (world.json `shop_hubs`, matched against the
  place name and its card) get a trader when the scene is built. `buy` and `sell` use the world's
  `price_list`; traders pay half the listed price and only buy what is on the list. Bought items
  keep their effect (a healing potion heals when you use it). No trader, not for sale, or not
  enough coins: refused, no time passes. Autocomplete offers what is for sale and what you can sell.
- Evolutions (world.json `evolutions`, per race): each entry has `to`, `min_power`, and optionally
  `requires_item` (an exact item you carry, used up), `requires_quest` (a number of completed
  quests), `power_mult` and `skill`. The World Voice tells you once when you qualify; type
  `evolve` to accept. Race, power, rank and skills change in the engine; the narrator only describes
  it. Without the conditions, `evolve` is refused and tells you what each evolution needs.
- People remember you. Talking (up to friendly), helping (new `help` action), attacking and
  finishing someone's job change how they feel about you (-3 to +3) by fixed engine rules, with
  short engine-written notes. Everyone present, and what they remember, goes to the narrator.
  Named characters are the same person everywhere; a generic "guard" is remembered only where you
  met them. `/people` lists everyone you have met.
- The narrator now sees your skills.

Old saves: `sgm refresh N` gives a save the new world rules (shops, prices, evolutions).

## 0.5.0
Game
- Loot: defeated generic creatures drop items from the world's loot table (dice decide). Drops lie
  on the ground until you take them. Named canon characters never drop loot.
- EP growth: every level-up multiplies your Existence Value (world.json `progression`), and the
  World Voice announces the increase and any new rank.
- The world moves on: places remember when you left. Coming back after days, the engine rolls the
  world's event table once per day you were away (world.json `world_events`). Scars, mood and
  people who left show up in the scene and the narration.
- Memory: 20 recent facts in full plus a condensed day-by-day digest of everything older, all
  engine-written. Context raised to 12,288 tokens (scripts/ollama-tune.sh keeps it on the GPU).
- The narrator says "you". Third-person drafts are rewritten, never deleted.
- Debug log (SGM_DEBUG=1) and /debug: every draft, every audit problem, every timing.
- Model calls stop the moment a JSON answer is complete (no more 3-minute runaway generations),
  have token and time caps, and report live progress.
- Fixed: places that share a name with a faction (Beast Kingdom Eurazania) can be traveled to.

App
- Autocomplete: `/` lists commands; while typing an action it suggests what is possible right
  now (items you can see, people present, exits, things you carry). Tab completes, arrows choose.
- Live loading line: what the model is doing, elapsed time, a token progress bar and tokens/s.
  "Reading the story so far" means the model is still taking in the context.
- Dice roll on screen, then the story types itself out (Esc shows it all at once).
- Boot screen, gradient logo, HP bar, turn dividers, quest counter, no scrollbar,
  footer with the model, context size and the speed of the last call.

Tools
- `sgm migrate OLD_DIR` brings your card fixes, wiki downloads and settings to a new version.
- Installer uses Omarchy's way of opening terminal apps when available.
