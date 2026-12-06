# The Christmas scene on the home screen (oteny_home)

Status: built; merged into radar `dev` (`3338b2e`) and otenydoo `main`
(`fcf2479`) on 6-Dec-2026; on production since 6-Dec-2026 (radar `main`
`c912876`, `oteny_home` 19.0.1.124, `crewradar` 19.0.14.9). Asked by Ries on
6-Dec-2026, the second Sunday of Advent.
The approved prototype is the artifact "Christmas Scene Prototype"
(https://claude.ai/artifact/9bQBJByQm8NTJhzaSWTZAn).

## Why

Ries asked for a Christmas animation on the home screen of `oteny_home`. It
follows the Advent calendar and the classic Christian symbols of Advent and
Christmas, with a snowy winter look.

## The term

**Christmas scene**: the painted band at the bottom of the home screen, the
Advent candles and the falling snow. Proposed by the agent and used by Ries.

## Agreed decisions (Ries, 6-Dec-2026)

1. **The background stays.** The scene does not replace the background of the
   home screen; a business paints that (crewradar paints the Cuneus teal wash in
   `crewradar/static/src/scss/home_screen.scss`). The scene is a band at the
   bottom of the screen, behind the app icons. The flakes have a faint
   blue-grey edge, so they show on a light background. Light mode is a winter
   dusk with a warm glow at the horizon; dark mode is the same scene at night,
   with stars.
2. **A classic painting, not silhouettes.** A first prototype in silhouettes
   was "too much line drawing and not very classic" (Ries). The scene is painted
   in full colour in the manner of a Renaissance crib: Mary in an ultramarine
   mantle over a red dress, Joseph in ochre and green with a staff, gold halos,
   a cross halo for the Child, the Child as the light of the stable, rays from
   the star, a stable of dressed stone and thatch with a Gothic window, a
   ruined column with a broken arch (the old order that passes), shepherds (one
   carries a lamb: the Good Shepherd), an angel with coloured wings, the Magi in
   crimson, emerald and purple with ermine and gold. A fine grain on the
   landscape makes it read as painted.
3. **Liturgical candle colours, in gilded altar candlesticks.** Three violet
   candles, one rose candle (the third, Gaudete Sunday) and a white Christ
   candle with a gold cross, each in a gilded candlestick with ruby knops. Ries
   rejected an evergreen wreath as "a 21st century wreath" that does not fit
   the classic style.
4. **The scene changes by date only.** No door to click, no state per day.
5. **The system parameter `oteny_home.christmas_scene` turns the scene on.** It
   is off by default, because `oteny_home` is generic and a business may not
   want Christian symbols. crewradar turns it on in
   `crewradar/data/oteny_home_data.xml`, as it sets `oteny_home.first_apps`.
6. **Each user can turn the scene off for their own account.** A small frosted
   switch with a star stands beside the candles, at the bottom left (on a phone
   at the top, beside the candles); a hover shows its label. It first stood in
   the bottom right corner, where Discuss shows its chat bubbles, and covered
   them (Ries, 6-Dec-2026). The choice is stored on the user account, in the
   field `show_christmas_scene` of `res.users.settings` (Ries asked for a
   setting per account, not per browser). The switch shows only when the system
   parameter is on and the date is in the season. The scene is on for a user
   until the user turns it off.
7. **Subtle movement.** The figures and the animals move slowly and a little,
   each on its own timing (Ries: "very subtle and smooth ... more natural"):
   Mary bows over the manger, Joseph and the shepherds shift their weight, the
   Child raises a hand in blessing, the ox and the donkey nod and the donkey
   flicks an ear, the sheep graze, the lamb looks around, the angel's wings
   beat, the camels nod and the kings sway in the saddle. The windows of
   Bethlehem and the stable lantern glow and flicker gently, in light mode too.
   With `prefers-reduced-motion` nothing moves and no snow falls.
8. **One text: the angel's banderole "GLORIA IN EXCELSIS DEO".** Latin needs no
   translation. The prototype used the web font Cinzel; the build uses a
   system serif font (Georgia, Times New Roman), so that no font file is
   downloaded. The switch's label and tooltip are translated with `_t`.

## The story, day by day

The browser's local date decides. The first Sunday of Advent is the fourth
Sunday before 25 December (29-Nov-2026, 28-Nov-2027).

- **From the first Sunday of Advent:** snow falls on hills, firs, cypresses, an
  olive tree and a far-off Bethlehem; the stable is dark, with one lantern. The
  Star of Bethlehem rises over Bethlehem, east of the stable, low and faint. It
  stays near the middle of the painting, so a phone shows it too.
- **The candles:** one more candle burns each Sunday: Hope, Peace, Joy (rose),
  Love. A candle that was lit earlier burns lower.
- **1 to 24 December:** Mary rides the donkey and Joseph leads it, over the
  crest and down the road to the stable, one stretch a day; they grow as they
  come near. The star climbs toward the stable and gets brighter.
- **24 December, Christmas Eve:** the Child lies in the manger and lights the
  stable; Mary kneels, Joseph stands, the ox and the donkey look on. The star
  stands over the stable with rays of light. An angel appears to the shepherds
  in their field. The Christ candle is lit.
- **25 December to 5 January:** the shepherds are at the crib, the angel is
  over the stable, and the Magi come over the eastern ridge on camels, one
  stretch a day.
- **6 January, Epiphany:** the Magi kneel at the crib with gold, frankincense
  and myrrh; the eldest has laid his crown down. The last day of the season.
- **From 7 January:** the normal home screen.

## Build steps, each with its check

1. **The season logic.** A pure function `christmasSeason(date)` in
   `oteny_home/static/src/christmas/christmas_season.js`. Check: HOOT tests on
   each day where the scene changes, for 2026 and 2027.
2. **The scene component.** An Owl component in the home screen template. The
   painting is five stacked SVG layers with one viewBox: the still, grained
   layers are painted once, and only the two layers with movement repaint, so
   the grain filter never runs again while figures move. One canvas draws the
   snow. The scene catches no clicks and screen readers skip it; it stops its
   animation when the home screen closes. Check: a HOOT test that the scene
   shows in the season and not outside it.
3. **The switches.** The system parameter goes to the session info
   (`models/ir_http.py`); the Boolean field `show_christmas_scene` (default
   `True`) on `res.users.settings` holds the user's choice; the web client
   reads it from `user.settings` and writes it with `user.setUserSettings`.
   Check: a Python test for the session info and the default, and HOOT tests
   that the switch hides the scene and writes the setting, and that neither the
   scene nor the switch shows when the parameter is off.
4. **The styles.** `christmas_scene.scss` and `christmas_scene.dark.scss`,
   loaded through the manifest globs that exist. Check: a browser walk on
   `crmain` over the Cuneus wash, in light and dark mode, at desktop and phone
   width.
5. **crewradar turns it on.** A record for `oteny_home.christmas_scene` in
   `crewradar/data/oteny_home_data.xml`; a new record in a `noupdate` file is
   created on the next upgrade of crewradar.
6. **Release.** `python -m riverdeploy commit-with-otenydoo` from `~/oteny/radar`
   when Ries asks for the commit, then dev, test1 and main before Christmas Eve.

## Progress

- 6-Dec-2026: design agreed in three prototype rounds; build started.
- 6-Dec-2026: built, not committed. `oteny_home` 19.0.1.123:
  `models/ir_http.py` (the parameter in the session info),
  `models/res_users_settings.py` (`show_christmas_scene`),
  `static/src/christmas/` (`christmas_season.js`, `christmas_painting.js`,
  `snow_fall.js`, `christmas_scene.js/.xml/.scss/.dark.scss`), the home screen
  template and component; crewradar `data/oteny_home_data.xml` turns it on.
  Tests on `cr-test`: `tests/test_session_info.py` (2 tests),
  `static/tests/christmas_scene.test.js` (8 HOOT tests), crewradar
  `test_radar_new_menu_and_home_order`; 0 failed of 12, all 156 HOOT tests
  green. Browser walk on `crmain`: light and dark mode at desktop width, phone
  width, the switch kept off over a reload.
- Found in the build: Odoo's Sass compiler (libsass) computes `max(12px,
  1.4vw)` itself and stops the whole style bundle ("Incompatible units"); the
  value goes through `unquote()`. HOOT's mocked `Date` fills the missing parts of
  `new Date(y, m, d)` from its clock, elapsed milliseconds included, so the
  season builds every date from all seven parts. A HOOT test changes a user
  setting by patching the `settings` getter of `user`; a user rebuilt from a
  copy of the mocked session stops the web client from rendering.
- The logo that crewradar draws in the bottom right corner
  (`crewradar/static/src/scss/home_menu_background.scss`, fixed, 200×94 px) lay
  on the painting and the switch. A first fix lifted it above the painting.
  Decided after Ries saw it on his own screen (6-Dec-2026): on the home screen
  of `oteny_home` the logo stands in the top left corner at half size (100×47
  px), in every season. It is the `::before` of `.o_oteny_home`: absolute in
  the corner from 768 px wide; below that it takes its own line at the top of
  the page, because a phone has no room beside the search box. The Enterprise
  home menu keeps the old corner.
- Ries's screen (about 2000×990 px) showed two faults that a check at 1440 px
  missed. (1) The painting filled the width, so on a screen wider than 3.75
  times the band's height its top was cut off: no star, no roof peak, a hard
  line across the screen. Now `ChristmasScene.fitLayers` (a ResizeObserver)
  fits it by height on a wide screen (`preserveAspectRatio` "xMidYMax meet"),
  centred, and the hills, the snow and some trees run on to x -1200 and 2400,
  so the landscape reaches both edges; a narrow screen still crops the sides
  ("slice"). (2) The switch covered the chat bubbles of Discuss: it moved
  beside the candles. Ries asked for one coherent background from the icons to
  the painting: the glow at the horizon now starts invisible at the top of the
  band and is softer (`--OtenyChristmas-horizonA` 0.55 light, 0.5 dark).
- The test of every layout from 6-Dec-2026, with a chat bubble open: 1280×720,
  1440×900, 1920×1080, 2000×990, 2560×1440, 3440×1440, 1024×768, 768×1024,
  600×900 and 375×812, light and dark. A script measured that the star, the
  roof and the town lie inside the band, that the switch touches no chat
  bubble, icon or candle, that the logo touches no search box, icon, candle,
  switch or painting, and that the page does not scroll sideways. All passed,
  after two more fixes it found: the full-size logo on the search box at 768 px,
  and the star outside a phone's view in early Advent.
