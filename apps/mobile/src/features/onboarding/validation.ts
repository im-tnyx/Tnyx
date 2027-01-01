export const codeLength = 6;

export function isValidEmail(value: string) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim());
}

export function normalizeCode(value: string) {
  return value.replace(/\D/g, '').slice(0, codeLength);
}

// Local preview limits only. Count Unicode code points without changing the input.
export const passwordMin = 8;
export const passwordMax = 64;

export function validatePassword(value: string, touched: boolean) {
  const length = Array.from(value).length;
  const valid = length >= passwordMin && length <= passwordMax;
  let error: string | undefined;
  if (length > passwordMax)
    error = `Use no more than ${passwordMax} characters.`;
  else if (touched && length > 0 && length < passwordMin)
    error = `Use at least ${passwordMin} characters.`;
  return { valid, error };
}

export const usernameMin = 3;
export const usernameMax = 16;

// Only ASCII case folding is permitted. Keep invalid characters visible for correction.
export function lowercaseUsername(value: string) {
  return value.replace(/[A-Z]/g, (letter) => letter.toLowerCase());
}

export function validateUsername(raw: string, touched: boolean) {
  const value = lowercaseUsername(raw.replace(/^ +| +$/g, ''));
  let error: string | undefined;
  if (!value) {
    if (touched) error = 'Enter a username.';
  } else if (/[^a-z0-9_]/.test(value)) {
    error = 'Use only a–z, numbers and underscores.';
  } else if (!/^[a-z]/.test(value)) {
    error = 'Start with a letter from a to z.';
  } else if (value.includes('__')) {
    error = 'Use one underscore at a time.';
  } else if (value.length > usernameMax) {
    error = `Use no more than ${usernameMax} characters.`;
  } else if (touched && value.length < usernameMin) {
    error = `Use at least ${usernameMin} characters.`;
  } else if (touched && value.endsWith('_')) {
    error = 'End with a letter or number.';
  }
  const valid = !error && value.length >= usernameMin && !value.endsWith('_');
  return { value, valid, error };
}

// The preview only requires a nonblank name. Preserve spelling and internal spacing.
export function validateFullName(raw: string, touched: boolean) {
  const value = raw.trim();
  const valid = value.length > 0;
  const error = touched && !valid ? 'Enter your full name.' : undefined;
  return { value, valid, error };
}

// The preview shows +91 separately. Only remove it from a complete pasted number.
export function normalizeMobileNumber(raw: string) {
  const digits = raw.replace(/[\s()-]/g, '');
  if (/^\+91\d{10}$/.test(digits)) return digits.slice(3);
  return /^\d+$/.test(digits) ? digits : raw.trim();
}

export function validateMobileNumber(value: string, touched: boolean) {
  const valid = value === '' || /^\d{10}$/.test(value);
  const error =
    !valid && (touched || value.length > 10 || /\D/.test(value))
      ? 'Enter 10 digits or leave this blank.'
      : undefined;
  return { valid, error };
}
