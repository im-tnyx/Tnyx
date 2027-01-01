import { Button, type ActionProps } from '../buttons/Button';
import type { IconName } from './iconRegistry';

type IconButtonProps = Omit<ActionProps, 'title'> & {
  name: IconName;
  accessibilityLabel: string;
};

export function IconButton({
  name,
  accessibilityLabel,
  ...props
}: IconButtonProps) {
  return (
    <Button {...props} variant="quiet" icon={name} title={accessibilityLabel} />
  );
}
