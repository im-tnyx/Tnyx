# TNYX visual design contract

**Purpose:** own the mobile visual contract. **Status:** Stage 3 Owner-approved direction; Core Theme implementation published at `3ac11f3`; native/device/visual acceptance pending. Numerical scales and geometry below are development candidates, not finalized production branding.

[Repository](../../README.md) · [Parent ADR-011](../architecture/mobile-foundation.md#application-design-system) · [Technical contract](../../apps/mobile/src/core/theme/README.md) · [Preview and acceptance](../development/mobile-preview.md) · [Documentation presentation](DOCUMENTATION_DESIGN.md)

## Identity and appearance

The current source of implemented semantic colors is [`semantic.ts`](../../apps/mobile/src/core/theme/tokens/semantic.ts). The table below is a compact visual reference to its neutral foundation; values are implementation observations, not new Owner branding decisions. The documentation palette is governed separately by [documentation design](DOCUMENTATION_DESIGN.md).

| Neutral role | Light | Dark |
| --- | --- | --- |
| Canvas | `#F5F5F5` | `#090909` |
| Surface | `#FFFFFF` | `#171717` |
| Primary text | `#171717` | `#FAFAFA` |
| Surface border | `#737373` | `#A3A3A3` |

Canvas and primary text stay neutral for every Accent choice. Solid is the default surface; the border remains visible without accent hue.

Typography roles in source: title **36/44**, body **16/25**, label **15/23**, caption **13/21** (font size/line height). Spacing **8/16/24/32**, shared control minimum **48** and card radius **16** are development measurements; the [device QA matrix](../development/mobile-preview.md#stage3-device-qa) owns visual acceptance. This table is text-first so it remains readable in GitHub Light/Dark modes and on narrow screens.

TNYX is monochrome-first: neutral black/white/grey canvas, surfaces, borders and primary text in Light and Dark. System follows OS changes; explicit Light/Dark overrides persist separately. The earlier green-tinted starter Home is not the production brand. No documentation lime/blue palette is copied into the mobile foundation.

Neutral is the default accent. Optional Green, Blue, Violet, Teal and Red affect selected controls, focus and explicitly accented actions only. They cannot recolor canvas, neutral surfaces or primary text. Reset to Monochrome resets appearance preferences to System mode, neutral accent, System Font and Solid. Optional preferences never replace the neutral foundation.

## Typography and geometry

System is the default font. The optional Inter and Nunito families provide Regular 400, Semibold 600 and Bold 700 from the installed font packages. Display/title, body, label and caption roles centralize size, line-height and weight. During load/error, readable System Font remains available; recovery must not require a custom font. Asset loading is not proof of native glyph metrics or weight correctness.

Development candidate scales: spacing8/16/24/32, control minimum48, control radius10, card radius16, maximum content width640. Typography: title36/44, body16/25, label15/23, caption13/21. These values support current Home/settings only and need Owner/native visual acceptance. No unused elevation/icon/motion catalogs are created. Current preview uses text labels rather than a speculative icon family. Future icons must have accessible names or be hidden when decorative.

## Surface and interaction language

Solid is complete and usable by default. Glass is optional, labeled Liquid Glass only when the installed iOS native API and OS capability checks succeed and Reduce Transparency is disabled. Unsupported/unknown/accessibility-restricted states resolve Solid while preserving the user's preference. Current Card is the single material boundary; no nested blur layers or custom native infrastructure. Native glass foreground contrast, platform appearance and performance require actual device review.

Buttons use visible labels and selected, disabled, pressed, loading and focus states. Selection is exposed to assistive technology, not conveyed only through accent hue. No animation implies a saved preference or workout.

In Signup, Email, verification code, Password, Username, Full Name, Date of Birth, Sex, Mobile Number, Units, Height, Current Weight, Activity Level and Goal share one fixed sheet with no Skip. Both verification code steps use the iOS number pad with the default return key, keeping Continue in the sheet without an extra Next toolbar. Android keeps its keyboard action. The sample password is masked by default. A labelled visibility toggle uses the shared icon button. A valid username format opens Full Name without checking availability. Full Name uses the same plain field with the Material Symbols Rounded `person` icon. Back restores the username.

Log In opens the same sheet design with Email alone. Continue reveals a masked Password field below the editable address and moves focus to Password. The primary action becomes Log In. Back clears Password and returns focus to Email. Forgot password? appears opposite Back and opens a separate recovery preview. Login and recovery have no Skip, setup progress or profile.

The shared header keeps Back on the left and a 26 sp bold TNYX wordmark at the center, including during authentication and completion. The row has a 48 dp minimum height. The right action can wrap without displacing the wordmark. Email, verification code and Password show neither setup progress nor a profile. From Username onward a single rounded 4 dp bar sits inside the sheet, above the question, aligned with Continue. The fill follows the current step on Continue and Back, using the Tio-World 1.2 second linear-to-ease-out curve. Reduce Motion shows the new value immediately. The accessible progress value always reflects the current step. Welcome keeps its original large wordmark. The sheet has 16 dp top padding and 24 dp side insets. Standard headings use 28 sp Bold and plain inputs use 24 sp Regular. Instructions remain for the code, password, username and sample phone number. Each preview retains the relevant privacy or storage notice.

The live profile above the sheet shows initials, name and username as they are typed. Age and sex appear in small rounded badges. The age badge updates on the date wheel. Height and weight join the profile after Continue. Age, sex, units, measurements and activity share 15 sp Semibold text, a minimum height of 40 dp and the same pill shape. Height scales with the system text size. Icons use 20 dp Material Symbols Rounded. Reduce Motion disables badge transitions. Returning to authentication hides the preview.

Short screens use a compact identity row below the header and let profile badges wrap. The profile and long option lists scroll independently. The question and Continue stay in the sheet.

Progress uses the current setup screen’s position divided by the number of visible setup screens. The same ordered list drives Back and Continue. Authentication and future screens outside the active path do not count. An optional field counts when its screen is shown, even if the user leaves it blank. The bar runs continuously from the first visible setup screen through Goal. Crossing from Mobile Number to Units keeps the same progress track and Continue button.

The development launcher under Appearance → Onboarding preview lets designers start at a specific screen. New shows all ten questions. Partial can omit Username, Mobile Number or both. Ready starts at Units with five fitness questions. Earlier answers use samples for direct entry. Only registered launcher runs expose Exit preview, which returns to the controls and grants no completion. On compact text steps the Material more icon provides this action. Welcome's registered flow retains Back and has no Skip.

Welcome → Skip for now and the launcher's Guest button open the same temporary Guest run. The centered header wordmark remains visible. The area above the sheet stays clear of sample profile information. Back stays at the top left, with Skip Setup at the top right. The sheet reuses Units and Goal with an editable Metric default and no required goal. The primary button stays mounted as its label changes from Continue to Go to Home. A guest can leave either step via Skip Setup. Both paths open blank Home without a ring or celebration. Progress reflects the visible questions, currently 50% and 100%.

A nonblank sample name opens Date of Birth and dismisses the keyboard. The profile shows the calculated age. The date appears once, with a three-letter month on the wheel. The sheet contains the Day, Month and Year wheels, preview notice and Continue. Date, Height and Weight use one Core wheel picker with three equal-width columns. They share a 48 dp tinted center band with a thin accent outline, 12 dp corners, 22 sp selected text and the same fade and tilt. Each wheel shows three 48 dp rows in a 144 dp viewport. The decimal point and unit divider sit on column boundaries without moving the values. The wheel uses 70% of the inner width and can expand for text and touch targets. Scroll, tap a row or use the adjustable accessibility controls to choose a date. The initial sample requires an explicit choice. Reduce Motion skips the wheel tilt, animated tap scrolling, content fade, progress transition and notice row animation. Native material animations remain platform controlled and require device acceptance.

On Sex, three single-select cards use Material Symbols Rounded, visible labels and radio semantics. The three 92 dp tiles sit in a row with an icon on the upper left, a selection indicator on the upper right and a label below. On small screens or at larger text sizes they switch to stacked options. A tinted fill, an accent border and a checkmark indicate selection. Continue stays disabled until a card is chosen, then opens Mobile Number. Back restores the date. Returning to Sex restores the in-memory selection.

Mobile Number uses the shared plain field with a fixed India +91 prefix and numeric keyboard. Continue accepts a blank input or ten sample digits. The number stays out of the profile preview. Leaving the step dismisses the keyboard, and Back restores the draft. There is no verification or storage.

Units opens with Metric selected. The top control shows Metric, Imperial and Custom in one horizontal row. Three rows below it let the user choose Weight (kg or lb), Height (cm or ft/in) and Distance (km or miles) independently. Selected segments use the theme accent. Mixed units select Custom automatically. Tapping Custom restores the last custom selection, or keeps the current units on first use.

At standard text size the unit system track is 40 dp high and the measurement tracks are 36 dp high. Each option keeps a 48 dp minimum touch height. The selected segment sits 2 dp inside the track. Larger text can expand the controls. Accessible labels spell out the abbreviations. The controls can scroll inside the permanent sheet while Continue stays visible. Back returns to Mobile Number and returning to Units retains the unit selections. Continue opens Height.

The Height wheel shows the current measurement. A thin divider separates the value from the unit inside a tinted selection band. The right wheel starts with the unit selected in Units. Scroll or tap it to switch between cm and ft/in. The other wheels show centimeters and tenths separated by a fixed decimal point, or feet (′) and inches (″). The sample starts at 170 cm (5 ft 7 in). The preview covers 100–250 cm, displayed to the nearest inch in ft/in. Switching units preserves the exact height until a number changes. Back shows the updated Height row and matching preset or Custom. Weight and Distance stay unchanged. Continue opens Current Weight.

Current Weight shows the confirmed height in the profile and the current weight on the wheel. The sheet shows whole units, a fixed decimal point, tenths and the selected weight unit. Scroll or tap the right wheel to switch between kg and lb. The sample starts at 75 kg (165.3 lb). The preview covers 30–200 kg (66.1–440.9 lb). Changing units preserves the underlying measurement. Back returns to Height, then Units shows the updated Weight row and matching preset or Custom. Continue opens Activity Level.

Activity Level keeps the height and weight badges above the sheet. Five single-select cards pair Material Symbols Rounded with a short description and an approximate daily step range. The preview follows Tio-World's order of Sedentary, Light, Active, Very Active and Dynamic. The ranges help people choose and can overlap. Activity and Goal share a compact list with a 60 dp minimum row height, 4 dp gaps, 22 dp symbols and 16 sp titles above 13 sp descriptions. Each row has a selection indicator. Only the chosen row has a tinted fill, accent outline and checkmark. Selection animates over 200 ms unless Reduce Motion is enabled. No card starts selected. Continue stays disabled until a choice is made. On short screens the list scrolls while progress and Continue stay in place. Back returns to Current Weight. Returning restores the selection. Continue opens Goal.

In the default registered flow, Goal adds the selected activity to the profile alongside height and weight. The sheet asks “What's your goal?” and shows Lose Weight, Maintain and Gain Weight in that order. Each card pairs a directional Material Symbol with a short description and a selection circle. The chosen card shows a checkmark and stronger border. Continue stays disabled until one goal is selected. Back returns to Activity Level, and changes to activity preserve the goal. Continue opens the completion ring.

The completion screen blends the sheet into the canvas while keeping the header and primary button mounted. A continuous 116 dp ring with a 6 dp stroke shows the percentage of locally validated questions. On completion, a checkmark replaces the number, light confetti appears and the title reads “Congratulations!”. Reduce Motion shows the result immediately without confetti. The primary button reads “Go to Home”. The animation never delays navigation. Back returns to the last visible question with selections intact. Home is an empty themed canvas in this development preview.

## Accessibility and responsive acceptance

Normal text and action text require4.5:1 contrast; large text3:1, meaningful control borders/focus3:1. Automated tests measure all semantic pairs on neutral surfaces in both modes, including every accent; transparent native compositing still needs device validation. Touch targets are at least48 logical units. Text scales without fixed text heights. ScreenScaffold and the fixed onboarding layout own scrolling and safe areas for their respective screens. Verify field focus and keyboard avoidance on forms.

Before production acceptance: Android/iOS large text and screen readers; narrow/wide layouts; OS/System/explicit theme switches; focus visibility and selected-state announcements; native font glyphs/weights and fallback; reduced transparency and Glass availability; cold reopen, persistence failure and recovery. Numerical geometry, native glass/font correctness and physical-device acceptance remain pending. This document authorizes no account, workout, backup or production release behavior.


## Visual acceptance matrix

All native/Owner results below remain UNVERIFIED. Use the [device QA matrix and evidence template](../development/mobile-preview.md#stage3-device-qa) for steps and records; this visual contract owns expected design outcomes, not a duplicate test log.

| Dimension | Visual expectation |
| --- | --- |
| Modes / accents | Neutral core across System/Light/Dark and all accents; selected/focus cues remain visible |
| Typography | System recovery stays readable; Inter and Nunito 400/600/700 glyphs, hierarchy and large text verified per platform |
| Materials | Solid always usable; supported Glass readable and compositing verified; Reduce Transparency forces Solid |
| Controls / layout | Labels, selected/loading states, focus borders, touch targets and narrow/wide scrolling remain usable |
| Motion | No custom animation today; future custom transitions require Reduce Motion acceptance |

The [documentation authority contract](../../README.md#documentation-authority) separates this approved visual direction from runtime implementation, technical usage, delivery evidence and historical checkpoints.


## WS-01 Welcome preview geometry

Owner-approved Welcome-specific control geometry: Get Started uses a full-width pill, 46 logical units visible at standard text size, a fully rounded border and a separate minimum48-unit interactive wrapper. Semantic `actionPrimary`/`actionForeground` own its colors; accent choices do not recolor the neutral canvas or primary text. Semibold text comes from AppText, including its existing font fallback. At large text sizes the pill can grow vertically rather than clip its label;46 is not a fixed text container height.

Welcome and Email use the shared primary action with a neutral pill shape. Appearance uses primary and secondary actions, with ChoiceButton for selected preferences. Skip for now and Log In are text actions with minimum48-unit targets, press feedback and visible focus. Safe areas, a growing center region, wrapping footer and scrollable content accommodate short/narrow screens. The tagline is candidate copy, not accepted production branding. Solid canvas remains usable for all surface selections; Welcome adds no Glass layer. Native notches, text metrics, focus, screen-reader announcements and touch geometry still require [WS-01 device QA](../development/mobile-preview.md#ws01-welcome-preview). No custom animation is introduced.
