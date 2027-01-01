import type { ComponentProps } from 'react';
import type { TextField } from '../../core/ui';

export type StepContent = {
  description: string;
  field: Pick<
    ComponentProps<typeof TextField>,
    | 'accessibilityLabel'
    | 'autoCapitalize'
    | 'keyboardType'
    | 'returnKeyType'
    | 'placeholder'
    | 'leadingIcon'
    | 'error'
    | 'value'
  > &
    (
      | { codeLength?: number; passwordVisibility?: never }
      | {
          codeLength?: never;
          passwordVisibility: NonNullable<
            ComponentProps<typeof TextField>['passwordVisibility']
          >;
        }
    );
};
