# Core icons

Use the public `core/ui` exports. Icon names come from the typed [registry](iconRegistry.ts).

```tsx
<IconButton name="arrow_back" accessibilityLabel="Back" onPress={onBack} />
<Button variant="quiet" title="Skip for now" trailingIcon="arrow_forward" onPress={onSkip} />
```

The button owns the accessible name and the minimum 48 dp target. Standalone `Icon` is decorative unless it has an accessible label. Use semantic tones. The medium size is 24 dp and the small size is 20 dp. Directional arrows mirror in RTL.

## Assets and license

Google [Material Symbols Rounded](https://developers.google.com/fonts/docs/material_symbols) at default weight 400, fill 0, grade 0 and optical size 24. The original SVGs are kept here with the [Apache 2.0 license](assets/LICENSE). Include the license with redistributed assets.

- [alternate_email](https://github.com/google/material-design-icons/blob/master/symbols/web/alternate_email/materialsymbolsrounded/alternate_email_24px.svg)
- [arrow_back](https://github.com/google/material-design-icons/blob/master/symbols/web/arrow_back/materialsymbolsrounded/arrow_back_24px.svg)
- [arrow_forward](https://github.com/google/material-design-icons/blob/master/symbols/web/arrow_forward/materialsymbolsrounded/arrow_forward_24px.svg)
- [calendar_today](https://github.com/google/material-design-icons/blob/master/symbols/web/calendar_today/materialsymbolsrounded/calendar_today_24px.svg)
- [check](https://github.com/google/material-design-icons/blob/master/symbols/web/check/materialsymbolsrounded/check_24px.svg)
- [computer](https://github.com/google/material-design-icons/blob/master/symbols/web/computer/materialsymbolsrounded/computer_24px.svg)
- [directions_bike](https://github.com/google/material-design-icons/blob/master/symbols/web/directions_bike/materialsymbolsrounded/directions_bike_24px.svg)
- [directions_car](https://github.com/google/material-design-icons/blob/master/symbols/web/directions_car/materialsymbolsrounded/directions_car_24px.svg)
- [directions_run](https://github.com/google/material-design-icons/blob/master/symbols/web/directions_run/materialsymbolsrounded/directions_run_24px.svg)
- [directions_walk](https://github.com/google/material-design-icons/blob/master/symbols/web/directions_walk/materialsymbolsrounded/directions_walk_24px.svg)
- [female](https://github.com/google/material-design-icons/blob/master/symbols/web/female/materialsymbolsrounded/female_24px.svg)
- [male](https://github.com/google/material-design-icons/blob/master/symbols/web/male/materialsymbolsrounded/male_24px.svg)
- [monitor_weight](https://github.com/google/material-design-icons/blob/master/symbols/web/monitor_weight/materialsymbolsrounded/monitor_weight_24px.svg)
- [more_horiz](https://github.com/google/material-design-icons/blob/master/symbols/web/more_horiz/materialsymbolsrounded/more_horiz_24px.svg)
- [person](https://github.com/google/material-design-icons/blob/master/symbols/web/person/materialsymbolsrounded/person_24px.svg)
- [square_foot](https://github.com/google/material-design-icons/blob/master/symbols/web/square_foot/materialsymbolsrounded/square_foot_24px.svg)
- [straighten](https://github.com/google/material-design-icons/blob/master/symbols/web/straighten/materialsymbolsrounded/straighten_24px.svg)
- [trending_down](https://github.com/google/material-design-icons/blob/master/symbols/web/trending_down/materialsymbolsrounded/trending_down_24px.svg)
- [trending_flat](https://github.com/google/material-design-icons/blob/master/symbols/web/trending_flat/materialsymbolsrounded/trending_flat_24px.svg)
- [trending_up](https://github.com/google/material-design-icons/blob/master/symbols/web/trending_up/materialsymbolsrounded/trending_up_24px.svg)
- [visibility](https://github.com/google/material-design-icons/blob/master/symbols/web/visibility/materialsymbolsrounded/visibility_24px.svg)
- [visibility_off](https://github.com/google/material-design-icons/blob/master/symbols/web/visibility_off/materialsymbolsrounded/visibility_off_24px.svg)

The PNGs are local raster exports of the SVG paths on their original viewBox. Export each new symbol as a black mask with transparency at 24, 48, 72 and 96 pixels. Keep the same basename with the standard `@2x`, `@3x` and `@4x` suffixes. Add one static require and set the RTL flag in the registry. Metro selects the density and React Native applies the theme tint. No app font, SVG transformer or network request is needed.
