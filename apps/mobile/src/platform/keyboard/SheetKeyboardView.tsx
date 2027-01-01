import type { ReactNode } from 'react';
import { KeyboardAvoidingView } from 'react-native';
import { useTheme } from '../../core/theme';

export function SheetKeyboardView({ children }: { children: ReactNode }) {
  const { components } = useTheme();
  return (
    <KeyboardAvoidingView
      behavior="padding"
      style={{ flex: 1, backgroundColor: components.sheet.background }}
    >
      {children}
    </KeyboardAvoidingView>
  );
}
