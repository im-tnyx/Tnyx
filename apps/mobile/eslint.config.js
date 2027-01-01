const { defineConfig } = require('eslint/config');
const expoConfig = require('eslint-config-expo/flat');

module.exports = defineConfig([
  expoConfig,
  {
    files: ['src/{app,features}/**/*.{ts,tsx}'],
    // The release guard renders before ThemeProvider is available.
    ignores: ['src/app/_layout.tsx'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: ['**/core/ui/*', '**/core/theme/*'],
              message: 'Use the public core/ui or core/theme exports.',
            },
          ],
          paths: [
            {
              name: 'react-native',
              importNames: [
                'Text',
                'Button',
                'Pressable',
                'TextInput',
                'TouchableOpacity',
                'TouchableHighlight',
              ],
              message:
                'Use AppText, Button and TextField from core/ui. Add shared visual states there.',
            },
          ],
        },
      ],
    },
  },
  {
    files: ['src/{core,platform}/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: [
                '**/features/**',
                '**/app/**',
                'expo-router',
                'expo-router/*',
              ],
              message:
                'Keep feature and navigation dependencies out of shared UI and platform code.',
            },
          ],
        },
      ],
    },
  },
  { ignores: ['.expo/**', 'dist/**', 'expo-env.d.ts'] },
]);
