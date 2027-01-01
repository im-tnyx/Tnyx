import { foundation } from './foundation';
import type { semantic } from './semantic';

export function componentTokens(colors: ReturnType<typeof semantic>) {
  return {
    button: {
      background: colors.accent,
      foreground: colors.onAccent,
      radius: foundation.radius.control,
      minHeight: foundation.controlMin,
    },
    action: {
      primary: {
        background: colors.actionPrimary,
        foreground: colors.actionForeground,
        border: 'transparent',
        focus: colors.actionForeground,
      },
      secondary: {
        background: colors.surface,
        foreground: colors.textPrimary,
        border: colors.surfaceBorder,
        focus: colors.focusRing,
      },
      quiet: {
        background: 'transparent',
        foreground: colors.textPrimary,
        border: 'transparent',
        focus: colors.focusRing,
      },
      radius: foundation.radius.pill,
      visibleMinHeight: 46,
      pressedOpacity: 0.8,
      disabledOpacity: 0.68,
    },
    field: {
      border: colors.surfaceBorder,
      focus: colors.focusRing,
      variants: {
        outlined: {
          background: colors.surface,
          borderWidth: foundation.stroke.control,
          paddingHorizontal: foundation.space.medium,
          paddingVertical: foundation.space.inset,
          fontSize: foundation.type.body.fontSize,
        },
        filled: {
          background: colors.surfaceRaised,
          borderWidth: 0,
          paddingHorizontal: foundation.space.medium,
          paddingVertical: foundation.space.inset,
          fontSize: foundation.type.body.fontSize,
        },
        plain: {
          background: 'transparent',
          borderWidth: 0,
          paddingHorizontal: 0,
          paddingVertical: foundation.space.small,
          fontSize: foundation.type.header.fontSize,
        },
      },
      code: {
        minHeight: foundation.controlMin + foundation.space.small,
        gap: foundation.space.small,
        radius: foundation.radius.field,
        background: colors.surfaceRaised,
        outline: 1,
        activeOutline: foundation.stroke.control,
      },
      radius: foundation.radius.field,
      minHeight: foundation.controlMin,
    },
    choice: {
      rowHeight: 60,
      tileHeight: 92,
      gap: foundation.space.small / 2,
      indicator: foundation.iconSize.small,
    },
    wheel: {
      height: foundation.controlMin * 3,
      rowHeight: foundation.controlMin,
      selectionHeight: foundation.controlMin,
      width: '70%' as const,
      columnMinWidth: 74,
      selectionColor: colors.selectionTint,
      selectionBorder: colors.accent,
      selectionRadius: foundation.radius.field,
      dividerColor: colors.surfaceBorder,
      dividerHeight: foundation.controlMin - 2 * foundation.space.inset,
      fontSize: 22,
      maxFontScale: 1.3,
      perspective: 250,
    },
    sheet: {
      background: colors.surface,
      radius: foundation.radius.sheet,
      headerMinHeight: foundation.controlMin,
      // 8 inset + 12 target padding + ~4 inside the 24 dp arrow aligns the ink with the sheet.
      headerInset: foundation.space.small,
    },
    card: {
      background: colors.surface,
      border: colors.surfaceBorder,
      radius: foundation.radius.card,
    },
  };
}
