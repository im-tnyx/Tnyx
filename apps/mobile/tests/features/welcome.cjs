const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const Module = require('node:module');
const ts = require('typescript');
const React = require('react');
const { create, act } = require('react-test-renderer');
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
globalThis.__DEV__ = true;
const originalLoad = Module._load;
const extensions = {
  '.ts': require.extensions['.ts'],
  '.tsx': require.extensions['.tsx'],
};
let os = 'light';
const phone = { width: 390, height: 844, fontScale: 1 };
let viewport = phone;
const I18nManager = { isRTL: false };
const listeners = new Set();
let saved;
let pendingRead;
let reads = 0;
let writes = 0;
const navigation = [];
let canGoBack = false;
const keyboard = { dismiss() {} };
const keyboardHeight = { value: 0 };
let reducedMotion = false;
const mockPlatform = { OS: 'ios' };
let hardwareBack;
let appStateChange;
let deviceDraft = null;
let beforeDraftDelete;
let draftReads = 0;
const draftOperations = [];
const previewKey = 'tnyx.preview.onboarding.v1';
const fades = [];
function useMockAnimatedValue(initial) {
  return React.useRef({
    value: initial,
    stopAnimation() {},
    setValue(value) {
      this.value = value;
    },
    interpolate: (config) => config,
    addListener(listener) {
      this.listener = listener;
      return 'scroll';
    },
    removeListener() {
      this.listener = undefined;
    },
  }).current;
}
const announcements = [];
const trees = [];
let theme;
Module._load = function (name, parent, main) {
  if (name.endsWith('.ttf')) return 1;
  if (name.endsWith('.png'))
    return require.resolve(name, {
      paths: [require('node:path').dirname(parent.filename)],
    });
  if (name === 'react-native-reanimated')
    return {
      __esModule: true,
      default: { View: 'AnimatedView' },
      cubicBezier: (...points) => points,
      FadeInDown: { duration: (ms) => ({ duration: ms }) },
      LinearTransition: { duration: (ms) => ({ duration: ms }) },
      useReducedMotion: () => reducedMotion,
      useAnimatedKeyboard: () => ({ height: keyboardHeight }),
      useAnimatedStyle: (getStyle) => ({
        get current() {
          return getStyle();
        },
      }),
    };
  if (name === 'react-native')
    return {
      Text: 'Text',
      Image: 'Image',
      I18nManager,
      TextInput: 'TextInput',
      KeyboardAvoidingView: 'KeyboardAvoidingView',
      Keyboard: keyboard,
      useAnimatedValue: useMockAnimatedValue,
      Easing: { quad: (x) => x * x, out: (curve) => (x) => 1 - curve(1 - x) },
      Animated: {
        View: 'FadeView',
        // Render all rows for deterministic tap tests, including off-screen
        // ones. Native windowing and snap positions are checked on device.
        FlatList: function MockWheelList({ data, renderItem, ...props }) {
          return React.createElement(
            'WheelScrollView',
            { ...props, data },
            data.map((item, index) =>
              React.createElement(
                React.Fragment,
                { key: index },
                renderItem({ item, index }),
              ),
            ),
          );
        },
        event:
          ([mapping]) =>
          ({ nativeEvent }) =>
            mapping.nativeEvent.contentOffset.y.listener?.({
              value: nativeEvent.contentOffset.y,
            }),
        timing: (value, options) => ({
          start(callback) {
            fades.push(options);
            value.value = options.toValue;
            callback?.({ finished: true });
          },
        }),
      },
      AppState: {
        addEventListener(event, handle) {
          assert.equal(event, 'change');
          appStateChange = handle;
          return {
            remove() {
              if (appStateChange === handle) appStateChange = undefined;
            },
          };
        },
      },
      BackHandler: {
        addEventListener(event, handle) {
          assert.equal(event, 'hardwareBackPress');
          hardwareBack = handle;
          return {
            remove: () => {
              if (hardwareBack === handle) hardwareBack = undefined;
            },
          };
        },
      },
      View: 'View',
      ScrollView: 'ScrollView',
      Pressable: 'Pressable',
      ActivityIndicator: 'ActivityIndicator',
      StyleSheet: { absoluteFill: { position: 'absolute', inset: 0 } },
      Platform: mockPlatform,
      useWindowDimensions: () => viewport,
      useColorScheme: () =>
        React.useSyncExternalStore(
          (cb) => {
            listeners.add(cb);
            return () => listeners.delete(cb);
          },
          () => os,
        ),
      AccessibilityInfo: {
        announceForAccessibility: (message) => announcements.push(message),
        isReduceTransparencyEnabled: async () => true,
        addEventListener: () => ({ remove() {} }),
      },
    };
  if (name === '@react-native-async-storage/async-storage')
    return {
      getItem: async (key) => {
        if (key === previewKey) {
          draftReads++;
          return deviceDraft;
        }
        reads++;
        return pendingRead ?? saved;
      },
      removeItem: async (key) => {
        assert.equal(key, previewKey);
        if (beforeDraftDelete) await beforeDraftDelete();
        deviceDraft = null;
        draftOperations.push(null);
      },
      setItem: async (_key, value) => {
        if (_key === previewKey) {
          draftOperations.push(value);
          deviceDraft = value;
          return;
        }
        writes++;
        saved = value;
      },
    };
  if (name === 'expo-font') return { loadAsync: async () => {} };
  if (name === 'expo-glass-effect')
    return {
      GlassView: 'GlassView',
      isGlassEffectAPIAvailable: () => false,
      isLiquidGlassAvailable: () => false,
    };
  if (name === 'react-native-safe-area-context')
    return {
      SafeAreaView: 'SafeAreaView',
      useSafeAreaInsets: () => ({ top: 59, bottom: 34, left: 0, right: 0 }),
      SafeAreaProvider: 'SafeAreaProvider',
    };
  if (name === 'expo-router')
    return {
      Slot: 'Slot',
      Redirect: 'Redirect',
      useFocusEffect: React.useEffect,
      router: {
        canGoBack: () => canGoBack,
        back: () => navigation.push(['back']),
        push: (path) => navigation.push(['push', path]),
        replace: (path) => navigation.push(['replace', path]),
      },
    };
  if (name === 'expo-status-bar') return { StatusBar: 'StatusBar' };
  return originalLoad(name, parent, main);
};
for (const extension of ['.ts', '.tsx'])
  require.extensions[extension] = (module, filename) =>
    module._compile(
      ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
        compilerOptions: {
          module: ts.ModuleKind.CommonJS,
          jsx: ts.JsxEmit.ReactJSX,
          esModuleInterop: true,
        },
      }).outputText,
      filename,
    );
const {
  ThemeProvider,
  useTheme,
} = require('../../src/core/theme/ThemeProvider.tsx');
const model = require('../../src/core/theme/model.ts');
const { semantic } = require('../../src/core/theme/tokens/semantic.ts');
const { foundation } = require('../../src/core/theme/tokens/foundation.ts');
const Welcome = require('../../src/app/welcome.tsx').default;
const Email = require('../../src/app/email.tsx').default;
const Login = require('../../src/app/login.tsx').default;
const Guest = require('../../src/app/guest.tsx').default;
const {
  onboardingConfig,
} = require('../../src/features/onboarding/onboardingConfig.ts');
const { buildFlow } = require('../../src/features/onboarding/flowEngine.ts');
const {
  BottomSheet,
  Button,
  IconButton,
  TextField,
} = require('../../src/core/ui');
const Home = require('../../src/app/appearance.tsx').default;
const Root = require('../../src/app/_layout.tsx').default;
function Probe() {
  const current = useTheme();
  React.useEffect(() => {
    theme = current;
  }, [current]);
  return null;
}
async function render(Screen = Welcome, preferences = {}) {
  saved = JSON.stringify({ version: 1, ...model.defaults, ...preferences });
  let tree;
  await act(async () => {
    tree = create(
      React.createElement(
        ThemeProvider,
        null,
        React.createElement(Probe),
        React.createElement(Screen),
      ),
    );
  });
  trees.push(tree);
  return tree;
}
const button = (tree, label) =>
  tree.root
    .findAllByType('Pressable')
    .find((node) => node.props.accessibilityLabel === label);
const text = (tree) => labelsIn(tree.root);
const labelsIn = (node) =>
  node
    .findAllByType('Text')
    .map((node) => node.children.join(''))
    .join('\n');
const style = (value) =>
  Object.assign({}, ...[value].flat(Infinity).filter(Boolean));
test.beforeEach(() => {
  viewport = phone;
  pendingRead = undefined;
  deviceDraft = null;
  draftReads = 0;
  draftOperations.length = 0;
  beforeDraftDelete = undefined;
  reducedMotion = false;
  fades.length = 0;
  os = 'light';
  I18nManager.isRTL = false;
  reads = 0;
  writes = 0;
  navigation.length = 0;
  canGoBack = false;
  announcements.length = 0;
  globalThis.__DEV__ = true;
});
test.afterEach(async () => {
  await act(async () => {
    for (const tree of trees.splice(0)) tree.unmount();
  });
  globalThis.__DEV__ = true;
});
test.after(() => {
  Module._load = originalLoad;
  for (const [extension, handler] of Object.entries(extensions)) {
    if (handler) require.extensions[extension] = handler;
    else delete require.extensions[extension];
  }
});

test('Welcome follows real provider modes, accents, fonts and Solid fallback', async () => {
  for (const mode of model.modes)
    for (const accent of model.accents)
      for (const font of model.fonts) {
        const tree = await render(Welcome, {
          mode,
          accent,
          font,
          surface: 'glass',
        });
        const resolved = model.resolveMode(mode, os);
        assert.equal(
          tree.root.findByType('ScrollView').props.style.backgroundColor,
          semantic(resolved, accent).canvas,
        );
        assert.equal(tree.root.findAllByType('GlassView').length, 0);
        const primary = button(tree, 'Get Started');
        assert.equal(
          primary.children[0].props.style.backgroundColor,
          theme.colors.actionPrimary,
        );
        const label = primary.findByType('Text');
        assert.equal(
          style(label.props.style).color,
          theme.colors.actionForeground,
        );
        assert.equal(
          style(label.props.style).fontFamily,
          font === 'system'
            ? 'System'
            : font === 'inter'
              ? 'TnyxInterSemibold'
              : 'TnyxNunitoSemibold',
        );
        await act(async () => tree.unmount());
        trees.pop();
      }
  const tree = await render(Welcome, { mode: 'system' });
  await act(async () => {
    os = 'dark';
    for (const cb of listeners) cb();
  });
  assert.equal(
    tree.root.findByType('ScrollView').props.style.backgroundColor,
    semantic('dark', 'neutral').canvas,
  );
});

test('safe-area scroll layout and expanding pill preserve targets without fixed text heights', async () => {
  const tree = await render();
  const scroll = tree.root.findByType('ScrollView');
  assert.equal(scroll.props.bounces, false);
  assert.equal(scroll.props.automaticallyAdjustContentInsets, false);
  assert.equal(scroll.props.contentInsetAdjustmentBehavior, 'never');
  assert.equal(scroll.props.contentContainerStyle.flexGrow, 1);
  const safe = scroll.findByType('SafeAreaView');
  const content = safe.children[0];
  assert.equal(content.props.style.width, '100%');
  const skip = button(tree, 'Skip for now');
  assert.equal(skip.parent.parent.props.style.alignItems, 'flex-end');
  assert.equal(content.props.style.paddingHorizontal, foundation.space.large);
  assert.equal(safe.props.edges.top, 'additive');
  assert.equal(safe.props.style.paddingTop, 12);
  assert.equal(safe.props.edges.bottom, 'off');
  assert.equal(
    skip.props.style({ pressed: false }).justifyContent,
    'flex-start',
  );
  assert.equal(skip.children[0].props.style.paddingVertical, 0);
  assert.equal(skip.children[0].props.style.paddingHorizontal, 0);
  for (const label of ['Get Started', 'Skip for now', 'Log In']) {
    const node = button(tree, label);
    const s = node.props.style({ pressed: false });
    assert.ok(s.minWidth >= 48);
    if (label !== 'Log In') assert.ok(s.minHeight >= 48);
    assert.equal(s.maxWidth, '100%');
    assert.equal(node.props.accessibilityRole, 'button');
    assert.equal(node.findByType('Text').props.numberOfLines, undefined);
    assert.equal(node.findByType('Text').props.allowFontScaling, undefined);
  }
  const primary = button(tree, 'Get Started');
  assert.equal(primary.props.style({ pressed: false }).width, '100%');
  assert.equal(primary.children[0].props.style.minHeight, 46);
  assert.equal(primary.children[0].props.style.height, undefined);
  assert.ok(primary.children[0].props.style.borderRadius >= 23);
  assert.equal(
    style(primary.findByType('Text').props.style).textAlign,
    'center',
  );
  const login = button(tree, 'Log In');
  assert.equal(login.parent.parent.props.style.flexWrap, 'wrap');
  assert.equal(
    login.parent.parent.props.style.paddingTop,
    foundation.space.small,
  );
  assert.equal(login.props.style({ pressed: false }).justifyContent, 'center');
  assert.equal(login.children[0].props.style.paddingVertical, 0);
  assert.equal(login.parent.parent.props.style.paddingBottom, 34 + 12);
  assert.ok(
    foundation.type.label.lineHeight +
      login.props.hitSlop.top +
      login.props.hitSlop.bottom >=
      foundation.controlMin,
  );
  const prefix = tree.root
    .findAllByType('Text')
    .find((n) => n.children.join('') === 'Already have an account?');
  assert.equal(prefix.props.onPress, undefined);
  assert.ok(text(tree).includes('Your training. Your progress.'));
  assert.ok(!text(tree).includes('DEVELOPMENT PREVIEW'));
  assert.ok(!text(tree).includes('not connected in this preview'));
});

test('focus and pressed cues remain visible on primary and text actions', async () => {
  for (const mode of ['light', 'dark']) {
    const tree = await render(Welcome, { mode });
    for (const label of ['Get Started', 'Skip for now', 'Log In']) {
      let node = button(tree, label);
      assert.ok(node.props.style({ pressed: true }).opacity < 1);
      await act(async () => node.props.onFocus());
      node = button(tree, label);
      assert.equal(
        node.children[0].props.style.borderColor,
        label === 'Get Started'
          ? theme.colors.actionForeground
          : theme.colors.focusRing,
      );
      await act(async () => node.props.onBlur());
      assert.equal(
        button(tree, label).children[0].props.style.borderColor,
        'transparent',
      );
    }
  }
});

test('Welcome opens signup, login and Guest separately without any new I/O', async () => {
  const originalFetch = globalThis.fetch;
  let requests = 0;
  globalThis.fetch = () => {
    requests++;
    throw Error('Unexpected network');
  };
  try {
    const tree = await render();
    const initialReads = reads;
    const skip = button(tree, 'Skip for now');
    assert.match(
      skip.props.accessibilityHint,
      /guest setup without an account/,
    );
    await act(async () => skip.props.onPress());
    assert.deepEqual(navigation.splice(0), [['push', '/guest']]);
    assert.doesNotMatch(text(tree), /not implemented/);
    assert.equal(announcements.length, 0);
    assert.equal(draftReads, 0);
    assert.equal(reads, initialReads);
    assert.equal(writes, 0);
    assert.equal(requests, 0);
    assert.deepEqual(navigation, []);
    await act(async () => button(tree, 'Get Started').props.onPress());
    await act(async () => button(tree, 'Log In').props.onPress());
    assert.deepEqual(navigation, [
      ['push', '/email'],
      ['push', '/login'],
    ]);
    assert.equal(requests, 0);
    assert.equal(writes, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

function loginForm(tree) {
  const fields = () => tree.root.findAllByType('TextInput');
  const press = (label) => act(async () => button(tree, label).props.onPress());
  const change = (index, value) =>
    act(async () => fields()[index].props.onChangeText(value));
  const submit = (index) =>
    act(async () => fields()[index].props.onSubmitEditing());
  return { fields, press, change, submit };
}

test('Login keeps the editable email above a separate masked password in the same sheet', async () => {
  for (const mode of ['light', 'dark']) {
    reducedMotion = mode === 'dark';
    canGoBack = mode === 'light';
    if (reducedMotion) viewport = { width: 320, height: 568, fontScale: 1 };
    const tree = await render(Login, { mode });
    const sheet = tree.root.findByType(BottomSheet);
    const { fields, press, change, submit } = loginForm(tree);
    const email = tree.root.findByType('TextInput');
    assert.equal(email.props.keyboardType, 'email-address');
    assert.equal(button(tree, 'Forgot password?'), undefined);
    await change(0, 'alex');
    await submit(0);
    assert.equal(button(tree, 'Continue').props.disabled, true);
    assert.match(text(tree), /Enter a valid email/);
    await change(0, 'alex@example.com');
    if (reducedMotion) await submit(0);
    else await press('Continue');
    assert.equal(fields().length, 2);
    const password = fields()[1];
    assert.equal(fields()[0], email);
    assert.equal(email.props.value, 'alex@example.com');
    assert.equal(email.props.autoFocus, false);
    assert.equal(password.props.autoFocus, true);
    assert.equal(password.props.secureTextEntry, true);
    assert.equal(password.props.returnKeyType, 'done');
    assert.equal(password.props.autoComplete, 'off');
    assert.equal(password.props.importantForAutofill, 'no');
    assert.equal(button(tree, 'Log In').props.disabled, true);
    assert.equal(button(tree, 'Continue'), undefined);
    assert.equal(button(tree, 'Skip'), undefined);
    assert.equal(button(tree, 'Resend code'), undefined);
    assert.equal(
      tree.root.findAllByProps({ accessibilityRole: 'progressbar' }).length,
      0,
    );
    assert.doesNotMatch(text(tree), /6-digit|username|8–64/i);
    await change(1, 'test');
    assert.equal(button(tree, 'Log In').props.disabled, false);
    await press('Show password');
    assert.equal(password.props.secureTextEntry, false);
    await change(0, 'edited');
    assert.equal(password.props.value, '');
    assert.equal(password.props.secureTextEntry, true);
    await submit(0);
    assert.match(text(tree), /Enter a valid email address/);
    assert.match(email.props.accessibilityHint, /Enter a valid email address/);
    if (reducedMotion) {
      assert.equal(
        tree.root.findAllByType(TextField)[0].props.error,
        undefined,
      );
      assert.doesNotMatch(text(tree), /Test password only/);
    }
    await change(1, 'test');
    await submit(1);
    assert.equal(button(tree, 'Log In').props.disabled, true);
    await change(0, 'edited@example.com');
    await submit(0);
    assert.equal(password.props.value, '');
    await change(1, 'test');
    if (reducedMotion) await submit(1);
    else await press('Log In');
    assert.match(text(tree), /No login was attempted/);
    assert.equal(password.props.value, '');
    assert.equal(button(tree, 'Log In').props.disabled, true);
    await change(1, 'another');
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assert.equal(tree.root.findByType('TextInput'), email);
    assert.equal(email.props.value, 'edited@example.com');
    assert.equal(button(tree, 'Forgot password?'), undefined);
    await press('Continue');
    assert.equal(fields()[1].props.value, '');
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    await press('Back');
    await press('Back');
    assert.deepEqual(navigation.splice(0), [
      canGoBack ? ['back'] : ['replace', '/'],
    ]);
  }
  assert.equal(writes, 0);
});

test('Only Forgot password opens a separate recovery draft and never changes the login address', async () => {
  const tree = await render(Login);
  const sheet = tree.root.findByType(BottomSheet);
  const { fields, press, change, submit } = loginForm(tree);
  await change(0, 'alex@example.com');
  await press('Continue');
  await change(1, 'samplepass');
  await press('Forgot password?');
  assert.equal(
    tree.root.findByType('TextInput').props.value,
    'alex@example.com',
  );
  await change(0, 'invalid');
  await submit(0);
  assert.equal(button(tree, 'Continue').props.disabled, true);
  await change(0, 'other@example.com');
  await press('Continue');
  assert.equal(fields()[0].props.value, '');
  assert.equal(fields()[0].props.keyboardType, 'number-pad');
  assert.equal(fields()[0].props.returnKeyType, 'default');
  await change(0, '12-345');
  assert.equal(button(tree, 'Continue').props.disabled, true);
  await change(0, '123456');
  await press('Continue');
  assert.match(text(tree), /Create a new password/);
  assert.equal(fields()[0].props.secureTextEntry, true);
  assert.equal(fields()[0].props.returnKeyType, 'done');
  assert.equal(fields()[0].props.value, '');
  await change(0, 'short');
  assert.equal(button(tree, 'Reset password').props.disabled, true);
  await change(0, 'samplepass');
  await press('Reset password');
  assert.match(text(tree), /No password was changed/);
  assert.equal(fields()[0].props.value, '');
  await press('Back');
  assert.equal(fields()[0].props.value, '');
  await press('Back');
  assert.equal(fields()[0].props.value, 'other@example.com');
  await press('Back');
  assert.equal(fields()[0].props.value, 'alex@example.com');
  assert.equal(fields()[1].props.value, '');
  assert.equal(fields()[1].props.secureTextEntry, true);
  assert.equal(tree.root.findByType(BottomSheet), sheet);
  assert.deepEqual(navigation, []);
  assert.equal(writes, 0);
});

test('startup shows the Welcome brand until preferences resolve', async () => {
  let finish;
  pendingRead = new Promise((resolve) => {
    finish = resolve;
  });
  const tree = await render(require('../../src/app/index.tsx').default);
  const hidden = () =>
    tree.root
      .findAllByType('View')
      .filter(
        (node) =>
          node.props.accessibilityElementsHidden &&
          node.props.pointerEvents === 'none',
      );
  assert.ok(text(tree).includes('Your training. Your progress.'));
  assert.equal(hidden().length, 2);
  assert.equal(
    tree.root.findByType('ActivityIndicator').props.accessibilityLabel,
    'Loading TNYX',
  );
  await act(async () => finish(saved));
  assert.equal(hidden().length, 0);
  assert.equal(tree.root.findAllByType('ActivityIndicator').length, 0);
  assert.ok(button(tree, 'Get Started'));
});

test('Welcome and Appearance previews link to each other', async () => {
  const tree = await render(Home);
  assert.ok(text(tree).includes('Appearance'));
  assert.ok(button(tree, 'Retry saving appearance') === undefined);
  assert.ok(button(tree, 'Reset to Monochrome'));
  await act(async () => button(tree, 'Open Welcome preview').props.onPress());
  assert.deepEqual(navigation, [['push', '/welcome']]);
  const welcome = await render();
  await act(async () => button(welcome, 'Appearance').props.onPress());
  assert.deepEqual(navigation.at(-1), ['replace', '/appearance']);
});

test('production root remains fail-closed and direct Welcome and Login cannot mount preview state', async () => {
  globalThis.__DEV__ = false;
  let tree, login, root;
  await act(async () => {
    tree = create(React.createElement(Welcome));
    login = create(React.createElement(Login));
    root = create(React.createElement(Root));
  });
  trees.push(tree, login, root);
  assert.equal(login.toJSON(), null);
  assert.equal(tree.toJSON(), null);
  assert.ok(
    text(root).includes('This foundation is not a production application.'),
  );
  assert.equal(root.root.findAllByType('Slot').length, 0);
  assert.equal(root.root.findAllByType(ThemeProvider).length, 0);
  assert.equal(reads, 0);
  assert.equal(writes, 0);
  assert.deepEqual(navigation, []);
});

test('Welcome and Email share the neutral pill and themed field across appearances', async () => {
  for (const mode of ['light', 'dark']) {
    const preferences = { mode, accent: 'blue', font: 'nunito' };
    const welcome = await render(Welcome, preferences);
    const email = await render(Email, preferences);
    for (const [tree, label] of [
      [welcome, 'Get Started'],
      [email, 'Continue'],
    ]) {
      const primary = tree.root
        .findAllByType(Button)
        .find((node) => node.props.title === label);
      assert.equal(primary.props.variant, 'primary');
      assert.equal(primary.props.expand, true);
      assert.equal(
        button(tree, label).children[0].props.style.backgroundColor,
        theme.colors.actionPrimary,
      );
    }
    const sheet = email.root.findByType(BottomSheet);
    const root = email.root.findByType('KeyboardAvoidingView');
    assert.equal(root.props.behavior, 'padding');
    assert.equal(root.props.style.backgroundColor, theme.colors.surface);
    const safeArea = email.root.findAllByType('SafeAreaView')[0];
    assert.equal(safeArea.props.style.backgroundColor, theme.colors.surface);
    assert.equal(
      root.findByType('SafeAreaView').props.style.backgroundColor,
      theme.colors.canvas,
    );
    const back = button(email, 'Back');
    assert.equal(
      back.props.style({ pressed: false }).minWidth,
      foundation.controlMin,
    );
    const headerInset =
      email.root.findByType(IconButton).parent.props.style.paddingStart;
    const arrowPadding =
      (foundation.controlMin - foundation.iconSize.medium) / 2;
    assert.equal(headerInset + arrowPadding + 4, foundation.space.large);
    assert.equal(
      email.root.findByType('ScrollView').props.keyboardShouldPersistTaps,
      'handled',
    );
    const field = email.root.findByType(TextField).findByType('TextInput');
    assert.equal(field.props.style.fontFamily, 'TnyxNunitoRegular');
    assert.equal(field.props.style.borderColor, theme.colors.surfaceBorder);
    assert.equal(field.props.keyboardType, 'email-address');
    assert.equal(field.props.autoFocus, true);
    assert.equal(field.props.autoComplete, 'off');
    assert.equal(field.props.placeholder, 'you@example.com');
    assert.equal(field.props.style.minHeight, foundation.controlMin);
    assert.equal(field.props.style.paddingVertical, foundation.space.small);
    assert.match(text(email), /Enter your email/);
    assert.doesNotMatch(text(email), /Use an address you can access/);
    assert.equal(field.props.style.fontSize, 24);
    const title = email.root
      .findByProps({ accessibilityRole: 'header' })
      .findByType('Text');
    assert.equal(style(title.props.style).fontSize, 28);
    assert.equal(style(title.props.style).fontFamily, 'TnyxNunitoBold');
    const preview = email.root
      .findAllByType('Text')
      .find((node) => node.children.join('').startsWith('Preview only.'));
    assert.equal(style(preview.props.style).color, theme.colors.textSubtle);
    assert.equal(field.props.style.borderWidth, 0);
    assert.equal(field.props.style.backgroundColor, 'transparent');
    assert.match(text(email), /Preview only. No email will be sent/);
    assert.deepEqual(safeArea.props.edges, ['bottom']);
    assert.deepEqual(root.findByType('SafeAreaView').props.edges, [
      'top',
      'left',
      'right',
    ]);
    const outside = root.findByType('SafeAreaView').parent;
    assert.equal(outside.type, 'Pressable');
    assert.equal(outside.props.accessible, false);
    assert.equal(outside.props.focusable, false);
    assert.equal(outside.props.onPress, keyboard.dismiss);
    const form = email.root.findByType('ScrollView');
    assert.equal(form.findAllByType(Button).length, 0);
    assert.equal(form.findAllByType(TextField).length, 1);
    await act(async () => field.props.onFocus());
    assert.equal(field.props.style.borderColor, theme.colors.focusRing);
    await act(async () => field.props.onBlur());
    assert.equal(field.props.style.borderColor, theme.colors.surfaceBorder);
    assert.equal(button(email, 'Continue').props.disabled, true);
    await act(async () => field.props.onChangeText('example@example.com'));
    assert.equal(button(email, 'Continue').props.disabled, false);
    await act(async () => button(email, 'Continue').props.onPress());
    assert.match(text(email), /No code was sent/);
    assert.equal(email.root.findByType(BottomSheet), sheet);
    assert.equal(email.root.findByType('ScrollView'), form);
    assert.equal(email.root.findByType('TextInput'), field);
    assert.equal(email.root.findByType('KeyboardAvoidingView'), root);
    assert.equal(button(email, 'Back'), back);
    assert.equal(field.props.keyboardType, 'number-pad');
    assert.equal(field.props.returnKeyType, 'default');
    assert.equal(field.props.inputAccessoryViewButtonLabel, undefined);
    assert.equal(field.props.value, '');
    assert.match(text(email), /example@example.com/);
    assert.equal(button(email, 'Continue').props.disabled, true);
    await act(async () => back.props.onPress());
    assert.equal(field.props.keyboardType, 'email-address');
    assert.equal(field.props.returnKeyType, 'next');
    assert.equal(field.props.value, 'example@example.com');
    await act(async () => field.props.onChangeText('invalid'));
    await act(async () => field.props.onBlur());
    assert.equal(button(email, 'Continue').props.disabled, true);
    assert.doesNotMatch(text(email), /No code was sent/);
  }
  assert.equal(writes, 0);
  assert.deepEqual(navigation, []);
});

test('Email preview stays behind the development guard', async () => {
  globalThis.__DEV__ = false;
  let tree;
  await act(async () => {
    tree = create(React.createElement(Email));
  });
  trees.push(tree);
  assert.equal(tree.toJSON(), null);
});

test('field treatments preserve keyboard behavior, focus and error feedback', async () => {
  for (const mode of ['light', 'dark']) {
    for (const variant of ['outlined', 'filled', 'plain']) {
      const tree = await render(
        () =>
          React.createElement(TextField, {
            variant,
            accessibilityLabel: 'Email address',
            keyboardType: 'email-address',
            error: 'Check your email address',
            helperText: 'Optional',
          }),
        { mode, accent: 'blue' },
      );
      const input = tree.root.findByType('TextInput');
      const initial = input.props.style;
      assert.equal(input.props.accessibilityLabel, 'Email address');
      assert.equal(input.props.keyboardType, 'email-address');
      assert.equal(input.props.underlineColorAndroid, 'transparent');
      assert.equal(
        initial.backgroundColor,
        {
          plain: 'transparent',
          filled: theme.colors.surfaceRaised,
          outlined: theme.colors.surface,
        }[variant],
      );
      assert.equal(
        initial.borderWidth,
        variant === 'outlined' ? foundation.stroke.control : 0,
      );
      assert.equal(text(tree), 'Check your email address');
      assert.equal(
        tree.root.findByType('Text').props.accessibilityRole,
        'alert',
      );
      await act(async () => input.props.onFocus());
      assert.equal(input.props.style.borderWidth, initial.borderWidth);
      assert.equal(
        input.props.style.paddingHorizontal,
        initial.paddingHorizontal,
      );
      const markers = () =>
        tree.root
          .findAllByType('View')
          .filter((n) => n.props.pointerEvents === 'none');
      if (variant === 'outlined')
        assert.equal(input.props.style.borderColor, theme.colors.focusRing);
      assert.equal(markers().length, 0);
      assert.equal(input.props.cursorColor, theme.colors.focusRing);
      await act(async () => input.props.onBlur());
      assert.equal(markers().length, 0);
    }
  }
});

test('button intent controls visible contrast and blocks repeated actions while loading', async () => {
  for (const mode of ['light', 'dark']) {
    for (const variant of ['primary', 'secondary', 'quiet']) {
      for (const state of ['enabled', 'loading', 'disabled']) {
        const tree = await render(
          () =>
            React.createElement(Button, {
              title: 'Action',
              variant,
              loading: state === 'loading',
              disabled: state === 'disabled',
              onPress() {},
            }),
          { mode, accent: 'blue' },
        );
        const node = button(tree, 'Action');
        const active = state === 'enabled';
        assert.equal(node.props.disabled, !active);
        assert.equal(node.props.accessibilityState.busy, state === 'loading');
        const resting = node.props.style({ pressed: false });
        const pressed = node.props.style({ pressed: true });
        assert.equal(pressed.opacity < resting.opacity, active);
        const surface = node.children[0].props.style;
        assert.equal(
          surface.backgroundColor,
          {
            primary: theme.colors.actionPrimary,
            secondary: theme.colors.surface,
            quiet: 'transparent',
          }[variant],
        );
        const foreground =
          state === 'loading'
            ? node.findByType('ActivityIndicator').props.color
            : style(node.findByType('Text').props.style).color;
        assert.equal(
          foreground,
          variant === 'primary'
            ? theme.colors.actionForeground
            : theme.colors.textPrimary,
        );
      }
    }
  }
});

test('iOS sheet follows keyboard frames in both directions and counts the safe area once', async () => {
  const {
    SheetKeyboardView,
  } = require('../../src/platform/keyboard/SheetKeyboardView.ios.tsx');
  const tree = await render(SheetKeyboardView);
  const viewport = tree.root.findByType('AnimatedView');
  assert.equal(tree.root.findAllByType('KeyboardAvoidingView').length, 0);
  const [surface, position] = viewport.props.style;
  assert.equal(surface.backgroundColor, theme.colors.surface);
  // The mocked iPhone bottom inset is 34. Include a direction reversal
  // before the keyboard has finished closing.
  for (const [height, expected] of [
    [0, 0],
    [15, 0],
    [34, 0],
    [84, 50],
    [199.5, 165.5],
    [336, 302],
    [200, 166],
    [280, 246],
    [150, 116],
    [20, 0],
    [0, 0],
  ]) {
    keyboardHeight.value = height;
    assert.equal(position.current.paddingBottom, expected);
  }
});

test('Auth has Back and one centered brand and one in-sheet setup bar follows the step in both directions with reduced motion support', async () => {
  for (const mode of ['light', 'dark']) {
    reducedMotion = mode === 'dark';
    const tree = await render(Email, { mode });
    const sheet = tree.root.findByType(BottomSheet);
    const header = sheet.findByType(IconButton).parent;
    const bars = () =>
      sheet.findAllByProps({ accessibilityRole: 'progressbar' });
    const press = (label) =>
      act(async () => button(tree, label).props.onPress());
    const type = (value) =>
      act(async () =>
        tree.root.findByType('TextInput').props.onChangeText(value),
      );
    for (const value of ['alex@example.com', '123456', 'samplepass']) {
      assert.equal(bars().length, 0);
      assert.equal(sheet.props.aboveSheet, null);
      await type(value);
      await press('Continue');
    }
    assert.equal(bars().length, 1);
    const track = bars()[0];
    const fill = () => track.findByType('AnimatedView').props.style;
    const panel = sheet.findByProps({
      title: 'Continue',
      variant: 'primary',
    }).parent;
    assert.equal(
      panel.findByProps({ accessibilityRole: 'progressbar' }),
      track,
    );
    assert.equal(
      header.findAllByProps({ accessibilityRole: 'progressbar' }).length,
      0,
    );
    assert.equal(
      panel
        .findByType('ScrollView')
        .findAllByProps({ accessibilityRole: 'progressbar' }).length,
      0,
    );
    assert.equal(track.props.style.width, '100%');
    assert.equal(header.props.style.flexDirection, 'row');
    assert.equal(header.props.style.minHeight, 48);
    assert.equal(labelsIn(header), 'TNYX');
    assert.equal(style(header.findByType('Text').props.style).fontSize, 26);
    assert.equal(
      labelsIn(sheet)
        .split('\n')
        .filter((t) => t === 'TNYX').length,
      1,
    );
    assert.equal(track.props.style.height, 4);
    assert.equal(track.props.style.backgroundColor, theme.colors.progressTrack);
    assert.equal(fill().backgroundColor, theme.colors.actionPrimary);
    assert.equal(fill().transitionDuration, reducedMotion ? 0 : 1200);
    assert.deepEqual(fill().transitionTimingFunction, [0.35, 0.91, 0.33, 0.97]);
    assert.equal(fill().width, reducedMotion ? '10%' : '0%');
    await act(async () => track.props.onLayout());
    assert.equal(fill().width, '10%');
    await type('alex_29');
    const preview = sheet.findAllByType('ScrollView')[0];
    assert.match(labelsIn(preview), /@alex_29/);
    assert.doesNotMatch(labelsIn(preview), /example\.com|123456|samplepass/);
    await press('Continue');
    assert.equal(fill().width, '20%');
    assert.deepEqual(track.props.accessibilityValue, {
      min: 0,
      max: 100,
      now: 20,
    });
    await type('Alex Morgan');
    assert.match(labelsIn(preview), /AM\nAlex Morgan\n@alex_29/);
    await press('Back');
    assert.equal(fill().width, '10%');
    assert.equal(
      sheet.findByProps({ accessibilityRole: 'progressbar' }),
      track,
    );
    await press('Back');
    assert.equal(bars().length, 0);
    assert.equal(sheet.props.aboveSheet, null);
    assert.doesNotMatch(text(tree), /Alex Morgan|@alex_29/);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
  }
});

test('On a short phone the live name sits below the brand and the picker profile keeps its own scroll area', async () => {
  viewport = { width: 320, height: 568, fontScale: 1 };
  const tree = await render(Email);
  const sheet = tree.root.findByType(BottomSheet);
  const header = sheet.findByType(IconButton).parent;
  const change = (value) =>
    act(async () =>
      tree.root.findByType('TextInput').props.onChangeText(value),
    );
  const press = (label) => act(async () => button(tree, label).props.onPress());
  for (const value of ['alex@example.com', '123456', 'samplepass', 'alex_29']) {
    await change(value);
    await press('Continue');
  }
  assert.equal(sheet.props.compact, true);
  const track = sheet.findByProps({ accessibilityRole: 'progressbar' });
  const panel = sheet.findByProps({
    title: 'Continue',
    variant: 'primary',
  }).parent;
  assert.equal(panel.findByProps({ accessibilityRole: 'progressbar' }), track);
  assert.ok(sheet.props.aboveSheet);
  const identity = sheet.findAllByType('ScrollView')[0];
  assert.match(labelsIn(identity), /@alex_29/);
  assert.equal(labelsIn(header), 'TNYX');
  assert.equal(header.findAllByType('TextInput').length, 0);
  await change('आर्या 李');
  assert.match(labelsIn(identity), /आ李\nआर्या 李\n@alex_29/);
  await change('Alexandria Rose Montgomery');
  assert.match(labelsIn(identity), /AM\nAlexandria Rose Montgomery/);
  await press('Continue');
  const profile = sheet.findByType('ScrollView');
  assert.equal(labelsIn(header), 'TNYX');
  assert.equal(
    profile.findAllByProps({ accessibilityRole: 'progressbar' }).length,
    0,
  );
  await act(async () =>
    profile.props.onLayout({ nativeEvent: { layout: { height: 110 } } }),
  );
  assert.match(labelsIn(profile), /Alexandria Rose Montgomery/);
  assertAgeOnly(profile);
  assertWheel(tree, ['15', 'Jun', '2000']);
  assert.equal(panel.findAllByType('WheelScrollView').length, 3);
  assert.equal(track.props.accessibilityValue.now, 30);
  await press('Back');
  assert.doesNotMatch(labelsIn(header), /June|yrs|example\.com|samplepass/);
  assert.equal(tree.root.findByType(BottomSheet), sheet);
  assert.equal(writes, 0);
});

test('OTP preview clears the code on Continue and Back without verifying it', async () => {
  const tree = await render(Email);
  const field = tree.root.findByType('TextInput');
  const change = async (value) =>
    act(async () => field.props.onChangeText(value));
  const press = async (title) =>
    act(async () => button(tree, title).props.onPress());
  const progress = () =>
    tree.root.findAllByProps({ accessibilityRole: 'progressbar' }).length;
  assert.equal(progress(), 0);
  await change('alex@example.com');
  await act(async () => field.props.onSubmitEditing());
  assert.equal(progress(), 0);
  assert.equal(tree.root.findAllByType('TextInput').length, 1);
  assert.equal(field.props.caretHidden, true);
  assert.deepEqual(
    fades.map((fade) => [fade.toValue, fade.duration]),
    [
      [0, 90],
      [1, 220],
    ],
  );
  await change('01a2');
  assert.equal(field.props.value, '012');
  assert.equal(button(tree, 'Continue').props.disabled, true);
  await change('01');
  assert.equal(field.props.value, '01');
  await press('Resend code');
  assert.match(text(tree), /Resend unavailable/);
  await change('012 345-67');
  assert.equal(field.props.value, '012345');
  assert.equal(button(tree, 'Continue').props.disabled, false);
  assert.match(text(tree), /0\n1\n2\n3\n4\n5/);
  await press('Continue');
  assert.equal(progress(), 0);
  assert.match(text(tree), /Use a sample password/);
  assert.equal(tree.root.findByType('TextInput').props.value, '');
  assert.equal(button(tree, 'Continue').props.disabled, true);
  await press('Back');
  assert.equal(progress(), 0);
  const restored = tree.root.findByType('TextInput');
  assert.equal(restored.props.value, '');
  await act(async () => restored.props.onChangeText('123'));
  await act(async () => {
    assert.equal(hardwareBack(), true);
  });
  assert.equal(progress(), 0);
  assert.equal(restored.props.value, 'alex@example.com');
  assert.equal(hardwareBack, undefined);
  await press('Continue');
  assert.equal(restored.props.value, '');
  assert.deepEqual(navigation, []);
  assert.equal(writes, 0);
});

test('reduced motion swaps email and code in place without a timed fade', async () => {
  reducedMotion = true;
  const tree = await render(Email);
  const field = tree.root.findByType('TextInput');
  await act(async () => field.props.onChangeText('alex@example.com'));
  await act(async () => button(tree, 'Continue').props.onPress());
  assert.equal(field.props.keyboardType, 'number-pad');
  assert.deepEqual(fades, []);
});

test('Back leaves the email step through the route and handles direct entry', async () => {
  for (const history of [true, false]) {
    canGoBack = history;
    const tree = await render(Email);
    const back = button(tree, 'Back');
    const field = tree.root.findByType('TextInput');
    await act(async () => field.props.onChangeText('alex@example.com'));
    await act(async () => button(tree, 'Continue').props.onPress());
    await act(async () => back.props.onPress());
    assert.equal(tree.root.findByType('TextInput'), field);
    assert.equal(field.props.value, 'alex@example.com');
    assert.deepEqual(navigation, []);
    await act(async () => back.props.onPress());
    assert.deepEqual(navigation.splice(0), [
      history ? ['back'] : ['replace', '/'],
    ]);
  }
  assert.equal(writes, 0);
});

test('OTP has six equal visual slots and one accessible input across themes', async () => {
  const { OtpSlots } = require('../../src/core/ui/inputs/OtpSlots.tsx');
  for (const mode of ['light', 'dark']) {
    const tree = await render(Email, { mode });
    const input = tree.root.findByType('TextInput');
    await act(async () => input.props.onFocus());
    await act(async () => input.props.onChangeText('alex@example.com'));
    await act(async () => button(tree, 'Continue').props.onPress());
    assert.match(text(tree), /Enter 6-digit code/);
    const row = tree.root.findByType(OtpSlots).findByType('View');
    assert.equal(row.props.pointerEvents, 'none');
    assert.equal(row.props.accessibilityElementsHidden, true);
    assert.equal(row.props.importantForAccessibility, 'no-hide-descendants');
    assert.equal(row.children.length, 6);
    const tokens = theme.components.field.code;
    function assertFocus(position) {
      row.children.forEach((slot, index) => {
        const { style } = slot.props;
        assert.equal(style.flex, 1);
        assert.ok(style.minHeight >= foundation.controlMin);
        assert.equal(
          style.borderWidth,
          index === position ? tokens.activeOutline : tokens.outline,
        );
      });
    }
    assertFocus(0);
    await act(async () => input.props.onChangeText('01-2'));
    assertFocus(3);
    await act(async () => input.props.onChangeText('01'));
    assertFocus(2);
    await act(async () => input.props.onChangeText('012 345'));
    assert.equal(button(tree, 'Continue').props.disabled, false);
    assert.equal(tree.root.findByType('TextInput'), input);
    await act(async () => input.props.onBlur());
    assertFocus(-1);
    await act(async () => button(tree, 'Back').props.onPress());
    assert.equal(tree.root.findAllByType(OtpSlots).length, 0);
    assert.equal(input.props.value, 'alex@example.com');
  }
});

test('Material arrows use local themed assets, mirror for RTL and keep one accessible action', async () => {
  for (const mode of ['light', 'dark']) {
    for (const rtl of [false, true]) {
      I18nManager.isRTL = rtl;
      const welcome = await render(Welcome, { mode, font: 'nunito' });
      const email = await render(Email, { mode, font: 'nunito' });
      const back = button(email, 'Back');
      const skip = button(welcome, 'Skip for now');
      assert.equal(skip.findByType('Text').children.join(''), 'Skip for now');
      assert.equal(back.findAllByType('Text').length, 0);
      for (const [control, name, size] of [
        [back, 'arrow_back', 24],
        [skip, 'arrow_forward', 20],
      ]) {
        const image = control.findByType('Image');
        assert.equal(
          require('node:path').basename(image.props.source),
          name + '.png',
        );
        assert.equal(image.props.accessible, false);
        assert.equal(image.props.importantForAccessibility, 'no');
        assert.equal(image.props.style.tintColor, theme.colors.textPrimary);
        assert.equal(image.props.style.width, size);
        assert.equal(image.props.style.height, size);
        assert.deepEqual(
          image.props.style.transform,
          rtl ? [{ scaleX: -1 }] : undefined,
        );
        const resting = control.props.style({ pressed: false });
        assert.ok(resting.minWidth >= 48 && resting.minHeight >= 48);
        assert.ok(
          control.props.style({ pressed: true }).opacity < resting.opacity,
        );
        await act(async () => control.props.onFocus());
        assert.equal(
          control.children[0].props.style.borderColor,
          theme.colors.focusRing,
        );
        await act(async () => control.props.onBlur());
      }
    }
  }
});

test('password preview keeps the sheet, masks by default and clears on transition', async () => {
  for (const mode of ['light', 'dark']) {
    const tree = await render(Email, { mode });
    const field = () => tree.root.findByType('TextInput');
    const change = (value) =>
      act(async () => field().props.onChangeText(value));
    const press = (label) =>
      act(async () => button(tree, label).props.onPress());
    const sheet = tree.root.findByType(BottomSheet);
    const emailInput = field();
    await change('alex@example.com');
    await press('Continue');
    await change('01234');
    await act(async () => field().props.onSubmitEditing());
    assert.equal(field().props.keyboardType, 'number-pad');
    await change('012345');
    await press('Continue');
    const editor = field();
    assert.notEqual(editor, emailInput);
    assert.equal(editor.props.value, '');
    assert.equal(editor.props.secureTextEntry, true);
    assert.equal(editor.props.keyboardType, 'default');
    assert.equal(editor.props.autoComplete, 'off');
    assert.equal(editor.props.importantForAutofill, 'no');
    assert.equal(button(tree, 'Resend code'), undefined);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(tree.root.findAllByType('TextInput').length, 1);
    await change('1234567');
    assert.equal(button(tree, 'Continue').props.disabled, true);
    await act(async () => editor.props.onSubmitEditing());
    assert.match(text(tree), /at least 8/);
    await change('1234567😀');
    assert.equal(button(tree, 'Continue').props.disabled, false);
    await press('Show password');
    assert.equal(field(), editor);
    assert.equal(editor.props.secureTextEntry, false);
    assert.equal(editor.props.value, '1234567😀');
    await press('Hide password');
    assert.equal(editor.props.secureTextEntry, true);
    await change('a'.repeat(65));
    assert.equal(editor.props.value.length, 65);
    assert.match(text(tree), /no more than 64/);
    assert.equal(button(tree, 'Continue').props.disabled, true);
    await change('b'.repeat(64));
    assert.equal(button(tree, 'Continue').props.disabled, false);
    await press('Show password');
    await press('Continue');
    assert.notEqual(field(), editor);
    assert.equal(field().props.value, '');
    assert.equal(field().props.accessibilityLabel, 'Username');
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.match(text(tree), /Choose your username/);
    assert.equal(button(tree, 'Continue').props.disabled, true);
    await press('Back');
    assert.equal(field().props.value, '');
    assert.equal(field().props.secureTextEntry, true);
    await change('another sample');
    await press('Show password');
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assert.equal(field().props.keyboardType, 'number-pad');
    assert.equal(field().props.value, '');
    await change('000001');
    await press('Continue');
    assert.equal(field().props.value, '');
    assert.equal(field().props.secureTextEntry, true);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(writes, 0);
    assert.deepEqual(navigation, []);
  }
});

test('registered onboarding goes directly to required username in the same sheet', async () => {
  for (const mode of ['light', 'dark']) {
    const tree = await render(Email, { mode });
    const sheet = tree.root.findByType(BottomSheet);
    const field = () => tree.root.findByType('TextInput');
    const change = (value) =>
      act(async () => field().props.onChangeText(value));
    const submit = () => act(async () => field().props.onSubmitEditing());
    const disabled = () => button(tree, 'Continue').props.disabled;
    for (const value of ['alex@example.com', '012345', 'samplepass']) {
      await change(value);
      await submit();
    }
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(
      tree.root.findByProps({ accessibilityRole: 'progressbar' }).props
        .accessibilityValue.now,
      10,
    );
    assert.match(text(tree), /Choose your username/);
    assert.doesNotMatch(text(tree), /Skip|Account Setup/);
    assert.equal(button(tree, 'Skip'), undefined);
    assert.equal(field().props.value, '');
    assert.equal(field().props.autoComplete, 'off');
    assert.ok(!field().props.secureTextEntry);
    assert.equal(
      tree.root.findByType(TextField).props.leadingIcon,
      'alternate_email',
    );
    assert.equal(disabled(), true);
    await submit();
    assert.match(text(tree), /Enter a username/);
    for (const invalid of [
      'ab',
      '1abc',
      '_abc',
      'abc_',
      'a__b',
      'a.b',
      'a b',
      'a@b',
      'åbc',
      'Kbc',
      'abc\t',
      'a'.repeat(17),
    ]) {
      await change(invalid);
      assert.equal(field().props.value, invalid);
      assert.equal(disabled(), true);
      await submit();
      assert.equal(field().props.accessibilityLabel, 'Username');
      assert.doesNotMatch(text(tree), /Preview ends/);
    }
    for (const valid of ['a_1', 'b'.repeat(16), '  Alex_29  ']) {
      await change(valid);
      assert.equal(disabled(), false);
    }
    await act(async () => field().props.onBlur());
    assert.equal(field().props.value, 'alex_29');
    assert.match(text(tree), /Availability not checked/);
    assert.equal(field().props.returnKeyType, 'next');
    await submit();
    assert.equal(field().props.accessibilityLabel, 'Full name');
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assert.equal(field().props.accessibilityLabel, 'Username');
    assert.equal(field().props.value, 'alex_29');
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assert.equal(field().props.secureTextEntry, true);
    assert.equal(field().props.value, '');
    assert.equal(writes, 0);
    assert.deepEqual(navigation, []);
  }
});

test('Full Name requires a draft and opens the date picker in the same sheet', async () => {
  for (const mode of ['light', 'dark']) {
    const tree = await render(Email, { mode });
    const sheet = tree.root.findByType(BottomSheet);
    const field = () => tree.root.findByType('TextInput');
    const change = (value) =>
      act(async () => field().props.onChangeText(value));
    const press = (label) =>
      act(async () => button(tree, label).props.onPress());
    const submit = () => act(async () => field().props.onSubmitEditing());
    const disabled = () => button(tree, 'Continue').props.disabled;
    for (const value of [
      'alex@example.com',
      '012345',
      'samplepass',
      ' Alex_29 ',
    ]) {
      await change(value);
      await press('Continue');
    }
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(
      tree.root.findByProps({ accessibilityRole: 'progressbar' }).props
        .accessibilityValue.now,
      20,
    );
    assert.match(text(tree), /What's your full name\?/);
    assert.match(announcements.at(-1), /What's your full name\?/);
    assert.doesNotMatch(text(tree), /Skip|Account Setup|Availability/);
    assert.equal(button(tree, 'Skip'), undefined);
    assert.equal(field().props.accessibilityLabel, 'Full name');
    assert.equal(field().props.placeholder, 'Full name');
    assert.equal(field().props.value, '');
    assert.equal(field().props.autoCapitalize, 'words');
    assert.equal(field().props.autoComplete, 'off');
    assert.equal(field().props.returnKeyType, 'next');
    assert.equal(tree.root.findByType(TextField).props.leadingIcon, 'person');
    assert.equal(disabled(), true);
    await change('  \t  ');
    assert.equal(disabled(), true);
    await submit();
    assert.match(text(tree), /Enter your full name\./);
    assert.doesNotMatch(text(tree), /Preview ends/);
    for (const name of ['आर्या', '李', '  Zoë  O’Neil-Singh  ']) {
      await change(name);
      assert.equal(field().props.value, name);
      assert.equal(disabled(), false);
      assert.doesNotMatch(text(tree), /Enter your full name\./);
    }
    await submit();
    assert.match(text(tree), /When were you born/);
    assert.equal(tree.root.findAllByType('TextInput').length, 0);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    await press('Back');
    assert.equal(field().props.value, 'Zoë  O’Neil-Singh');
    await change('Alex Morgan');
    assert.doesNotMatch(text(tree), /Preview ends/);
    await press('Back');
    assert.equal(field().props.value, 'alex_29');
    assert.equal(field().props.autoCapitalize, 'none');
    await press('Continue');
    assert.equal(field().props.value, 'Alex Morgan');
    await press('Continue');
    assert.match(text(tree), /When were you born/);
    assert.doesNotMatch(text(tree), /Preview ends/);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(writes, 0);
    assert.deepEqual(navigation, []);
  }
});

test('birth dates clamp to month length and today, with age based on the local birthday', () => {
  const {
    localToday,
    changeBirthDate,
    ageInYears,
    firstYear,
  } = require('../../src/features/onboarding/birthDate.ts');
  const today = localToday(new Date(2027, 3, 12));
  assert.deepEqual(today, { year: 2027, month: 4, day: 12 });
  const jan = { year: 2000, month: 1, day: 31 };
  const leap = changeBirthDate(jan, 'month', 2, today);
  assert.deepEqual(leap, { year: 2000, month: 2, day: 29 });
  assert.equal(changeBirthDate(leap, 'year', 2001, today).day, 28);
  assert.equal(changeBirthDate(jan, 'month', 4, today).day, 30);
  assert.equal(changeBirthDate(jan, 'year', 1900, today).year, firstYear);
  assert.deepEqual(
    changeBirthDate({ ...jan, month: 12 }, 'year', 2028, today),
    today,
  );
  assert.equal(ageInYears({ year: 2000, month: 4, day: 13 }, today), 26);
  assert.equal(ageInYears({ year: 2000, month: 4, day: 12 }, today), 27);
  assert.equal(ageInYears(today, today), 0);
});

function sharedHighlight(picker) {
  const token = theme.components.wheel;
  const bands = picker.findAll(
    (node) =>
      node.type === 'View' &&
      node.props.pointerEvents === 'none' &&
      node.props.style?.width === '100%' &&
      node.props.style.height === token.selectionHeight,
  );
  assert.equal(bands.length, 1);
  const band = bands[0].props.style;
  assert.equal(band.backgroundColor, token.selectionColor);
  assert.equal(band.borderColor, token.selectionBorder);
  assert.equal(band.borderRadius, token.selectionRadius);
  assert.equal(band.borderWidth, 1);
  return band;
}

test('Core picker works outside onboarding and follows controlled changes without a sheet', async () => {
  const { WheelPicker } = require('../../src/core/ui');
  let setExternal;
  const changes = [];
  function Example() {
    const [index, setIndex] = React.useState(1);
    React.useEffect(() => {
      setExternal = setIndex;
    }, []);
    return React.createElement(WheelPicker, {
      columns: [
        {
          id: 'count',
          label: 'Count',
          items: ['1', '2', '3'],
          index,
          onSelect: (next) => {
            changes.push(next);
            setIndex(next);
          },
        },
      ],
    });
  }
  const tree = await render(Example);
  assert.equal(tree.root.findAllByType(BottomSheet).length, 0);
  const picker = tree.root.findByType(WheelPicker);
  sharedHighlight(picker);
  const column = picker.findByProps({ accessibilityRole: 'adjustable' });
  const view = column.findByType('WheelScrollView');
  assert.equal(column.props.accessibilityValue.text, '2');
  await act(async () => column.findAllByType('Pressable')[2].props.onPress());
  assert.equal(column.props.accessibilityValue.text, '3');
  await act(async () => setExternal(0));
  assert.equal(column.props.accessibilityValue.text, '1');
  assert.equal(column.findByType('WheelScrollView'), view);
  assert.deepEqual(changes, [2]);
  assert.equal(writes, 0);
  assert.deepEqual(navigation, []);
});

test('Core date, height and weight use the same row geometry and native scrolling', async () => {
  const {
    DateWheel,
    HeightWheel,
    WeightWheel,
    WheelPicker,
  } = require('../../src/core/ui');
  for (const mode of ['light', 'dark']) {
    reducedMotion = mode === 'light';
    viewport =
      mode === 'light' ? { width: 320, height: 568, fontScale: 1.3 } : phone;
    const select = () => {};
    const cases = [
      [
        DateWheel,
        {
          date: { day: 29, month: 2, year: 2024 },
          firstYear: 2020,
          maxDate: { day: 30, month: 6, year: 2026 },
        },
        ['29', 'Feb', '2024'],
      ],
      [HeightWheel, { valueMm: 1700, unit: 'cm' }, ['170', '0', 'cm']],
      [HeightWheel, { valueMm: 1700, unit: 'ft/in' }, ['5′', '7″', 'ft/in']],
      [WeightWheel, { valueKg: 75, unit: 'kg' }, ['75', '0', 'kg']],
      [WeightWheel, { valueKg: 75, unit: 'lb' }, ['165', '3', 'lb']],
    ];
    let reference;
    for (const [Component, props, labels] of cases) {
      const tree = await render(
        () =>
          React.createElement(Component, {
            ...props,
            onSelect: select,
            onUnitChange: select,
          }),
        { mode },
      );
      assertWheel(tree, labels);
      const picker = tree.root.findByType(WheelPicker);
      const geometry = {
        frame: picker.findAllByType('View')[0].props.style,
        highlight: sharedHighlight(picker),
      };
      // The percentage bounds must override the preferred width even at
      // larger text sizes, or the selection extends past the touch area.
      assert.equal(geometry.frame.minWidth, '70%');
      assert.equal(geometry.frame.maxWidth, '100%');
      assert.equal(
        geometry.frame.width,
        3 * 74 * Math.min(1.3, Math.max(1, viewport.fontScale)),
      );
      reference ??= geometry;
      assert.deepEqual(geometry, reference);
      const columns = picker.findAllByProps({
        accessibilityRole: 'adjustable',
      });
      for (const column of columns) {
        assert.equal(column.props.style.flex, 1);
        assert.equal(column.parent.parent.props.style.flex, 1);
        const native = column.findByType('WheelScrollView').props;
        assert.equal(native.decelerationRate, 'fast');
        assert.ok(native.initialNumToRender <= 12);
        const selected = native.contentOffset.y / 48;
        assert.ok(native.initialScrollIndex <= selected);
        assert.ok(
          native.initialScrollIndex + native.initialNumToRender > selected,
        );
        assert.deepEqual(native.getItemLayout(native.data, selected), {
          index: selected,
          length: 48,
          offset: native.contentOffset.y,
        });
        assert.equal(native.bounces, false);
        assert.equal(native.contentContainerStyle.paddingVertical, 48);
        const label = column.findAllByType('Text')[0];
        assert.equal(style(label.props.style).fontSize, 22);
        assert.equal(label.props.maxFontSizeMultiplier, 1.3);
      }
      const separator = picker
        .findAllByType('Text')
        .filter((node) => node.props.children === '.');
      assert.equal(
        separator.length,
        props.unit && props.unit !== 'ft/in' ? 1 : 0,
      );
      const dividers = picker
        .findAllByType('View')
        .filter(
          (node) =>
            node.props.style?.height === theme.components.wheel.dividerHeight &&
            node.props.style.width === 1,
        );
      assert.equal(dividers.length, props.unit ? 1 : 0);
    }
  }
});

function assertWheel(tree, expected) {
  const { WheelPicker } = require('../../src/core/ui');
  sharedHighlight(tree.root.findByType(WheelPicker));
  const wheels = tree.root.findAllByProps({ accessibilityRole: 'adjustable' });
  assert.deepEqual(
    wheels.map((node) => node.props.accessibilityValue.text),
    expected,
  );
  for (const wheel of wheels) {
    assert.equal(wheel.props.style.height, 144);
    assert.equal(
      wheel.findByType('WheelScrollView').props.snapToOffsets[1],
      48,
    );
  }
}
function assertAgeOnly(profile) {
  const ages = profile.findAll(
    (node) =>
      typeof node.props.accessibilityLabel === 'string' &&
      /years? old/.test(node.props.accessibilityLabel),
  );
  assert.equal(ages.length, 1);
  assert.doesNotMatch(labelsIn(profile), /\b(?:19|20)\d\d\b|June|February/);
  const age = ages[0];
  assert.equal(age.props.style.minHeight, 40);
  assert.equal(style(age.findByType('Text').props.style).fontSize, 15);
  return age;
}

test('DOB wheels require a choice, snap, clamp, preserve drafts and never save', async () => {
  for (const mode of ['light', 'dark']) {
    reducedMotion = mode === 'light';
    const tree = await render(Email, { mode });
    const sheet = tree.root.findByType(BottomSheet);
    const press = (label) =>
      act(async () => button(tree, label).props.onPress());
    for (const value of [
      'alex@example.com',
      '012345',
      'samplepass',
      'alex_29',
      'Alex Morgan',
    ]) {
      await act(async () =>
        tree.root.findByType('TextInput').props.onChangeText(value),
      );
      await press('Continue');
    }
    const wheels = () =>
      tree.root.findAllByProps({ accessibilityRole: 'adjustable' });
    const values = () =>
      wheels().map((node) => node.props.accessibilityValue.text);
    const adjust = (column, actionName) =>
      act(async () =>
        wheels()[column].props.onAccessibilityAction({
          nativeEvent: { actionName },
        }),
      );
    const scroll = (column) => wheels()[column].findByType('WheelScrollView');
    const drag = (column, index) =>
      act(async () => {
        const props = scroll(column).props;
        props.onScrollBeginDrag();
        props.onMomentumScrollEnd({
          nativeEvent: { contentOffset: { y: props.snapToOffsets[index] } },
        });
      });
    assert.deepEqual(
      wheels().map((node) => node.props.accessibilityLabel),
      ['Day', 'Month', 'Year'],
    );
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    const progress = sheet.findByProps({ accessibilityRole: 'progressbar' });
    assert.equal(progress.props.accessibilityValue.now, 30);
    const panel = sheet.findByProps({
      title: 'Continue',
      variant: 'primary',
    }).parent;
    assert.equal(
      panel.findAllByProps({ accessibilityRole: 'progressbar' }).length,
      1,
    );
    const summary = sheet.findByType('ScrollView');
    const labels = (area) =>
      area
        .findAllByType('Text')
        .map((node) => node.children.join(''))
        .join('\n');
    assert.match(labels(panel), /When were you born\?/);
    assert.doesNotMatch(labels(summary), /When were you born/);
    assert.match(labels(summary), /Alex Morgan\n@alex_29/);
    assert.match(labels(summary), /\d+ yrs?/);
    const age = assertAgeOnly(summary);
    assertWheel(tree, ['15', 'Jun', '2000']);
    assert.equal(
      age.props.entering?.duration,
      reducedMotion ? undefined : foundation.motion.stepEnter,
    );
    assert.equal(summary.findAllByType('WheelScrollView').length, 0);
    assert.equal(panel.findAllByType('WheelScrollView').length, 3);
    assert.equal(panel.findAllByType('ScrollView').length, 0);
    assert.doesNotMatch(
      labels(panel),
      /June 2000|years? old|Alex Morgan|@alex_29/,
    );
    assert.match(labels(panel), /Continue/);
    assert.notEqual(
      theme.components.wheel.selectionColor,
      theme.components.sheet.background,
    );
    assert.doesNotMatch(text(tree), /Skip|Resend|Preview ends/);
    assert.equal(button(tree, 'Skip'), undefined);
    assert.equal(button(tree, 'Continue').props.disabled, true);
    assert.deepEqual(values(), ['15', 'Jun', '2000']);
    await adjust(0, 'activate');
    assert.equal(button(tree, 'Continue').props.disabled, false);
    await act(async () => {
      const wheel = scroll(0).props;
      wheel.onScrollBeginDrag();
      wheel.onScroll({
        nativeEvent: { contentOffset: { y: wheel.snapToOffsets[17] } },
      });
    });
    assertWheel(tree, ['18', 'Jun', '2000']);
    await act(async () => {
      const wheel = scroll(0).props;
      wheel.onMomentumScrollEnd({
        nativeEvent: { contentOffset: { y: wheel.snapToOffsets[18] } },
      });
    });
    assertWheel(tree, ['19', 'Jun', '2000']);
    await adjust(1, 'decrement');
    await drag(0, 30);
    assert.deepEqual(values(), ['31', 'May', '2000']);
    await drag(1, 1);
    assert.deepEqual(values(), ['29', 'Feb', '2000']);
    assert.equal(scroll(0).props.snapToOffsets.length, 29);
    await adjust(2, 'increment');
    assertWheel(tree, ['28', 'Feb', '2001']);
    assertAgeOnly(summary);
    assert.equal(scroll(0).props.snapToOffsets.length, 28);
    await act(async () =>
      scroll(0).findAllByType('Pressable')[6].props.onPress(),
    );
    assert.deepEqual(values(), ['7', 'Feb', '2001']);
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assert.equal(tree.root.findByType('TextInput').props.value, 'Alex Morgan');
    assert.ok(sheet.props.aboveSheet);
    assert.match(labels(summary), /Alex Morgan\n@alex_29/);
    assert.doesNotMatch(labels(summary), /February/);
    assert.equal(sheet.findAllByType('WheelScrollView').length, 0);
    await press('Continue');
    assert.deepEqual(values(), ['7', 'Feb', '2001']);
    assertAgeOnly(sheet.findByType('ScrollView'));
    await press('Continue');
    assert.match(text(tree), /What's your sex\?/);
    assert.doesNotMatch(text(tree), /Preview ends/);
    await press('Back');
    assert.deepEqual(values(), ['7', 'Feb', '2001']);
    await adjust(0, 'increment');
    assert.deepEqual(values(), ['8', 'Feb', '2001']);
    assert.doesNotMatch(text(tree), /Preview ends/);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(writes, 0);
    assert.deepEqual(navigation, []);
  }
});

async function openSexStep(mode) {
  reducedMotion = mode === 'dark';
  const tree = await render(Email, {
    mode,
    accent: mode === 'dark' ? 'blue' : 'neutral',
  });
  const sheet = tree.root.findByType(BottomSheet);
  const press = (label) => act(async () => button(tree, label).props.onPress());
  for (const value of [
    'alex@example.com',
    '012345',
    'samplepass',
    'alex_29',
    'Alex Morgan',
  ]) {
    await act(async () =>
      tree.root.findByType('TextInput').props.onChangeText(value),
    );
    await press('Continue');
  }
  assert.equal(button(tree, 'Continue').props.disabled, true);
  await act(async () =>
    sheet
      .findByProps({ accessibilityLabel: 'Day' })
      .props.onAccessibilityAction({
        nativeEvent: { actionName: 'increment' },
      }),
  );
  await press('Continue');
  assert.equal(tree.root.findByType(BottomSheet), sheet);
  const progress = sheet.findByProps({ accessibilityRole: 'progressbar' });
  assert.equal(progress.props.accessibilityValue.now, 40);
  return { tree, sheet, press, progress };
}

test('Sex uses exclusive visual cards after DOB and opens Mobile in the same sheet', async () => {
  for (const mode of ['light', 'dark']) {
    const { tree, sheet, press, progress } = await openSexStep(mode);
    const group = sheet.findByProps({
      accessibilityRole: 'radiogroup',
    });
    const profile = sheet.findAllByType('ScrollView')[0];
    const panel = sheet.findByProps({
      title: 'Continue',
      variant: 'primary',
    }).parent;
    assert.equal(
      panel.findByProps({ accessibilityRole: 'progressbar' }),
      progress,
    );
    assert.equal(panel.findByProps({ accessibilityRole: 'radiogroup' }), group);
    assert.equal(
      profile.findAllByProps({ accessibilityRole: 'radiogroup' }).length,
      0,
    );
    assert.match(labelsIn(profile), /\d+ yrs?/);
    assert.doesNotMatch(labelsIn(profile), /Male|Female|Other/);
    assert.equal(group.props.accessibilityLabel, 'Sex');
    assert.equal(group.props.style.flexDirection, 'row');
    assert.equal(group.findAllByType('AnimatedView').length, 3);
    assert.ok(
      group
        .findAllByType('AnimatedView')
        .every((n) => n.props.style.minHeight === 92),
    );
    const options = () => group.findAllByProps({ accessibilityRole: 'radio' });
    assert.deepEqual(
      options().map(({ props }) => props.accessibilityLabel),
      ['Male', 'Female', 'Other'],
    );
    assert.match(announcements.at(-1), /What's your sex\?/);
    assert.doesNotMatch(text(tree), /Skip|years? old|June 2000|Preview ends/);
    assert.equal(sheet.findAllByType('WheelScrollView').length, 0);
    assert.equal(sheet.findAllByType('TextInput').length, 0);
    assert.equal(button(tree, 'Skip'), undefined);
    assert.equal(button(tree, 'Continue').props.disabled, true);
    assert.ok(
      options().every(
        ({ props }) => props.accessibilityState.checked === false,
      ),
    );
    const basename = require('node:path').basename;
    assert.deepEqual(
      options().map((node) => basename(node.findByType('Image').props.source)),
      ['male.png', 'female.png', 'more_horiz.png'],
    );
    for (const label of ['Female', 'Male', 'Other', 'Other']) {
      await press(label);
      assert.ok(labelsIn(profile).split('\n').includes(label));
      const checked = options().filter(
        ({ props }) => props.accessibilityState.checked,
      );
      assert.deepEqual(
        checked.map(({ props }) => props.accessibilityLabel),
        [label],
      );
      const icons = checked[0].findAllByType('Image');
      assert.equal(basename(icons[1].props.source), 'check.png');
      assert.ok(icons.every(({ props }) => !props.accessible));
      assert.equal(icons[0].props.style.tintColor, theme.colors.accent);
      assert.equal(icons[1].props.style.tintColor, theme.colors.onAccent);
      const tile = checked[0].findByType('AnimatedView').props.style;
      assert.equal(tile.backgroundColor, theme.colors.selectionTint);
      assert.equal(tile.borderColor, theme.colors.accent);
      assert.equal(tile.transitionDuration, reducedMotion ? 0 : 200);
      assert.equal(button(tree, 'Continue').props.disabled, false);
      assert.doesNotMatch(text(tree), /Preview ends/);
    }
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assertWheel(tree, ['16', 'Jun', '2000']);
    assert.equal(
      sheet.findAllByProps({ accessibilityRole: 'radio' }).length,
      0,
    );
    await press('Continue');
    assert.equal(button(tree, 'Other').props.accessibilityState.checked, true);
    await press('Continue');
    assert.match(text(tree), /What's your number/);
    assert.equal(progress.props.accessibilityValue.now, 50);
    assert.doesNotMatch(text(tree), /Preview ends/);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(writes, 0);
    assert.deepEqual(navigation, []);
  }
});

test('Setup progress and navigation follow the visible steps, independent of auth and group boundaries', () => {
  const {
    stepPosition,
  } = require('../../src/features/onboarding/onboardingPlan.ts');
  const full = buildFlow('registered');
  const withoutMobile = buildFlow('registered', 'Mobile');
  const short = { ...full, steps: full.steps.slice(0, 3) };
  for (const flow of [full, withoutMobile, short]) {
    const { steps } = flow;
    for (const auth of [
      'email',
      'code',
      'password',
      'loginEmail',
      'loginPassword',
      'resetEmail',
      'resetCode',
      'newPassword',
    ]) {
      assert.equal(stepPosition(auth, flow, true).progress, null);
    }
    assert.equal(stepPosition('password', flow, true).next, steps[0].id);
    steps.forEach(({ id }, index) => {
      const position = stepPosition(id, flow, true);
      assert.equal(position.previous, steps[index - 1]?.id ?? 'password');
      assert.equal(position.next, steps[index + 1]?.id ?? 'setupProgress');
      assert.equal(position.progress, (100 * (index + 1)) / steps.length);
    });
    assert.equal(stepPosition(steps.at(-1).id, flow, true).progress, 100);
  }
  assert.equal(stepPosition('sex', withoutMobile).next, 'units');
  assert.equal(stepPosition('units', withoutMobile).previous, 'sex');
  assert.equal(stepPosition('units', withoutMobile).progress, 500 / 9);
  assert.equal(
    stepPosition(
      'password',
      { ...full, steps: [], showCelebration: false },
      true,
    ).next,
    undefined,
  );
});

test('Mobile is optional and keeps the same sheet, Continue button and private draft across Back', async () => {
  for (const mode of ['light', 'dark']) {
    if (mode === 'dark') viewport = { width: 320, height: 568, fontScale: 1.3 };
    const { tree, sheet, press, progress } = await openSexStep(mode);
    const primary = button(tree, 'Continue');
    const input = () => tree.root.findByType('TextInput');
    const change = (value) =>
      act(async () => input().props.onChangeText(value));
    await press('Female');
    await press('Continue');
    assert.equal(progress.props.accessibilityValue.now, 50);
    assert.equal(button(tree, 'Continue'), primary);
    assert.equal(primary.props.disabled, false);
    assert.match(text(tree), /Optional/);
    assert.match(text(tree), /\+91/);
    assert.match(
      input().props.accessibilityLabel,
      /optional.*India.*10 digits/,
    );
    assert.equal(input().props.value, '');
    assert.equal(input().props.autoFocus, true);
    assert.equal(input().props.keyboardType, 'number-pad');
    assert.equal(input().props.autoComplete, 'off');
    assert.equal(input().props.importantForAutofill, 'no');
    assert.doesNotMatch(text(tree), /Skip|Verify|Resend code/);
    await press('Continue');
    assert.equal(progress.props.accessibilityValue.now, 60);
    assert.equal(button(tree, 'Continue'), primary);
    assert.match(text(tree), /Choose your units/);
    await press('Back');
    assert.equal(input().props.value, '');
    await change('12345');
    assert.equal(primary.props.disabled, true);
    await act(async () => input().props.onSubmitEditing());
    assert.match(text(tree), /Enter 10 digits/);
    await change('12345678901');
    assert.equal(primary.props.disabled, true);
    await change('12345abcde');
    assert.equal(primary.props.disabled, true);
    await change('9100000000');
    assert.equal(input().props.value, '9100000000');
    await change('+91 12345-67890');
    assert.equal(input().props.value, '1234567890');
    assert.equal(primary.props.disabled, false);
    assert.doesNotMatch(text(tree), /Enter 10 digits/);
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assert.equal(progress.props.accessibilityValue.now, 40);
    assert.equal(button(tree, 'Female').props.accessibilityState.checked, true);
    await press('Continue');
    assert.equal(input().props.value, '1234567890');
    await act(async () => input().props.onSubmitEditing());
    assert.equal(progress.props.accessibilityValue.now, 60);
    assert.match(text(tree), /Choose your units/);
    assert.doesNotMatch(text(tree), /1234567890|\+91/);
    assert.ok(
      announcements.every((message) => !message.includes('1234567890')),
    );
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(button(tree, 'Continue'), primary);
    await press('Back');
    assert.equal(input().props.value, '1234567890');
    await change('');
    assert.equal(primary.props.disabled, false);
  }
  assert.equal(writes, 0);
  assert.deepEqual(navigation, []);
});

async function openUnitsStep(mode, sex) {
  const flow = await openSexStep(mode);
  await flow.press(sex);
  await flow.press('Continue');
  await flow.press('Continue');
  return flow;
}

test('Units has an editable Metric default and restores the preset on Back from Height', async () => {
  for (const mode of ['light', 'dark']) {
    const { tree, sheet, press, progress } = await openUnitsStep(
      mode,
      'Female',
    );
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(progress.props.accessibilityValue.now, 60);
    assert.match(announcements.at(-1), /Choose your units/);
    const [top, picker] = sheet.findAllByType('ScrollView');
    const heading = picker.findByProps({ accessibilityRole: 'header' });
    assert.equal(heading.props.children, 'Choose your units');
    assert.equal(picker.props.style.flexShrink, 1);
    assert.equal(
      picker.findAllByProps({ accessibilityLabel: 'Continue' }).length,
      0,
    );
    assert.doesNotMatch(text(tree), /Skip|Preview ends/);
    assert.doesNotMatch(labelsIn(picker), /Female/);
    assert.match(labelsIn(top), /Female/);
    assert.match(labelsIn(top), /kg · cm · km/);
    assert.equal(button(tree, 'Skip'), undefined);
    assert.equal(sheet.findAllByType('TextInput').length, 0);
    const systems = picker.findByProps({
      accessibilityRole: 'radiogroup',
      accessibilityLabel: 'Unit system',
    });
    assert.equal(systems.props.style.flexDirection, 'row');
    assert.equal(systems.props.style.width, '100%');
    assert.deepEqual(
      picker
        .findAllByProps({ accessibilityRole: 'radiogroup' })
        .map((node) => node.props.accessibilityLabel),
      ['Unit system', 'Weight', 'Height', 'Distance'],
    );
    assert.deepEqual(
      systems
        .findAllByProps({ accessibilityRole: 'radio' })
        .map((node) => node.props.accessibilityLabel),
      ['Metric', 'Imperial', 'Custom'],
    );
    assert.equal(picker.findAllByType('Image').length, 0);
    assert.match(text(tree), /Metric\nImperial\nCustom\nWeight/);
    const metric = 'Metric';
    const imperial = 'Imperial';
    function assertSelected(expected) {
      const checked = sheet
        .findAllByProps({ accessibilityRole: 'radio' })
        .filter((node) => node.props.accessibilityState.checked);
      assert.deepEqual(
        checked.map((node) => node.findByType('Text').children[0]),
        expected === metric
          ? ['Metric', 'kg', 'cm', 'km']
          : ['Imperial', 'lb', 'ft/in', 'miles'],
      );
      assert.equal(
        button(tree, expected).findByType('View').props.style.backgroundColor,
        theme.colors.accent,
      );
      assert.equal(button(tree, 'Continue').props.disabled, false);
    }
    assertSelected(metric);
    await press('Continue');
    assert.match(text(tree), /How tall are you\?/);
    assertWheel(tree, ['170', '0', 'cm']);
    assert.doesNotMatch(text(tree), /Preview ends/);
    await press('Back');
    assertSelected(metric);
    for (const label of [imperial, metric, imperial, imperial]) {
      await press(label);
      assertSelected(label);
      assert.doesNotMatch(text(tree), /Preview ends/);
    }
    await press('Back');
    assert.match(text(tree), /What's your number/);
    await press('Back');
    assert.equal(button(tree, 'Female').props.accessibilityState.checked, true);
    assert.equal(progress.props.accessibilityValue.now, 40);
    await press('Continue');
    await press('Continue');
    assertSelected(imperial);
    await press('Continue');
    assertWheel(tree, ['5′', '7″', 'ft/in']);
    await press('Continue');
    assertWheel(tree, ['165', '3', 'lb']);
    assert.equal(progress.props.accessibilityValue.now, 80);
    await press('Continue');
    assert.equal(progress.props.accessibilityValue.now, 90);
    assert.match(text(tree), /5 ft 7 in/);
    assert.match(text(tree), /165\.3 lb/);
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assert.equal(progress.props.accessibilityValue.now, 80);
    assert.match(text(tree), /What's your weight\?/);
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assert.equal(progress.props.accessibilityValue.now, 70);
    assertWheel(tree, ['5′', '7″', 'ft/in']);
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assertSelected(imperial);
    assert.equal(progress.props.accessibilityValue.now, 60);
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assert.equal(progress.props.accessibilityValue.now, 50);
    assert.match(text(tree), /What's your number/);
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assert.match(text(tree), /What's your sex\?/);
    assert.doesNotMatch(text(tree), /Preview ends/);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(writes, 0);
    assert.deepEqual(navigation, []);
  }
});

test('Units uses slim tracks inside full-height touch targets', async () => {
  const { sheet } = await openUnitsStep('light', 'Other');
  const groups = sheet.findAllByProps({ accessibilityRole: 'radiogroup' });
  assert.equal(groups.length, 4);
  for (const group of groups) {
    const fullWidth = group.props.accessibilityLabel === 'Unit system';
    const track = group.findByProps({ pointerEvents: 'none' }).props.style;
    assert.equal(track.position, 'absolute');
    assert.equal(track.backgroundColor, theme.colors.surfaceRaised);
    for (const radio of group.findAllByProps({ accessibilityRole: 'radio' })) {
      const hitArea = radio.props.style({ pressed: false });
      assert.ok(hitArea.minHeight >= 48);
      assert.equal(
        hitArea.minHeight - track.top - track.bottom,
        fullWidth ? 40 : 36,
      );
      assert.equal(hitArea.paddingVertical - track.top, 2);
      assert.equal(radio.findByType('View').props.style.flexGrow, 1);
    }
  }
});

test('compact Units reserves the measured profile height and fits its badges beside one another', async () => {
  viewport = { width: 320, height: 568, fontScale: 1.3 };
  const { tree, sheet, press } = await openUnitsStep('dark', 'Female');
  const profile = sheet
    .findAllByType('ScrollView')
    .find((node) => labelsIn(node).includes('@alex_29'));
  assert.ok(profile);
  await act(async () =>
    profile.props.onLayout({ nativeEvent: { layout: { height: 89 } } }),
  );
  const block = profile
    .findAllByType('View')
    .find((node) => typeof node.props.onLayout === 'function');
  assert.ok(block);
  await act(async () =>
    block.props.onLayout({ nativeEvent: { layout: { height: 108 } } }),
  );
  assert.equal(profile.props.style.minHeight, 108 + foundation.space.small);
  assert.match(labelsIn(profile), /Female/);
  assert.match(labelsIn(profile), /kg · cm · km/);
  assert.equal(profile.findAllByType('Image').length, 0);
  await press('Imperial');
  assert.match(labelsIn(profile), /lb · ft\/in · miles/);
  await press('Continue');
  assert.equal(profile.props.style.minHeight, 0);
  await press('Continue');
  assert.match(labelsIn(profile), /5 ft 7 in/);
  assert.doesNotMatch(labelsIn(profile), /165\.3 lb/);
  assertWheel(tree, ['165', '3', 'lb']);
  assert.ok(profile.findAllByType('Image').length > 0);
});

test('Units fits presets side by side on short phones and keeps accessible labels and targets', async () => {
  viewport = { width: 320, height: 568, fontScale: 1 };
  const { tree, sheet, press } = await openUnitsStep('dark', 'Male');
  const presets = sheet.findByProps({ accessibilityLabel: 'Unit system' });
  assert.equal(presets.props.style.flexDirection, 'row');
  assert.equal(presets.findAllByType('Text').length, 3);
  const imperial = 'Imperial';
  assert.ok(button(tree, imperial));
  const feet = 'Height, feet and inches';
  const segment = () => button(tree, feet);
  const distance = () =>
    sheet.findByProps({
      accessibilityRole: 'radiogroup',
      accessibilityLabel: 'Distance',
    });
  const normalWidth = distance().props.style.minWidth;
  const appearance = () => segment().findByType('View').props.style;
  assert.ok(segment().props.style({ pressed: false }).minHeight >= 48);
  assert.equal(appearance().backgroundColor, 'transparent');
  await act(async () => segment().props.onFocus());
  assert.equal(appearance().borderColor, theme.colors.textPrimary);
  await press(feet);
  assert.equal(appearance().backgroundColor, theme.colors.accent);
  assert.equal(
    style(segment().findByType('Text').props.style).color,
    theme.colors.onAccent,
  );
  assert.equal(appearance().borderColor, theme.colors.onAccent);
  await act(async () => segment().props.onBlur());
  assert.equal(appearance().borderColor, 'transparent');
  assert.ok(segment().props.style({ pressed: true }).opacity < 1);
  viewport = { ...viewport, fontScale: 1.6 };
  await press('Custom');
  assert.equal(button(tree, 'Custom').props.accessibilityState.checked, true);
  await press(imperial);
  assert.ok(distance().props.style.minWidth > normalWidth);
  assert.equal(presets.props.style.flexDirection, 'row');
  assert.equal(segment().props.accessibilityState.checked, true);
  assert.equal(
    button(tree, 'Distance, miles').props.accessibilityState.checked,
    true,
  );
});

test('Weight, height and distance can be mixed independently and presets follow all three', async () => {
  const { tree, sheet, press } = await openUnitsStep('light', 'Other');
  const metric = 'Metric';
  const imperial = 'Imperial';
  const kg = 'Weight, kilograms';
  const lb = 'Weight, pounds';
  const cm = 'Height, centimeters';
  const feet = 'Height, feet and inches';
  const km = 'Distance, kilometers';
  const miles = 'Distance, miles';
  assert.match(
    text(tree),
    /Weight\nkg\nlb\nHeight\ncm\nft\/in\nDistance\nkm\nmiles/,
  );

  function check(weight, height, distance, system = 'Custom') {
    const groups = sheet.findAllByProps({ accessibilityRole: 'radiogroup' });
    const selected = groups.map((group) =>
      group
        .findAllByProps({ accessibilityRole: 'radio' })
        .filter((node) => node.props.accessibilityState.checked)
        .map((node) => node.props.accessibilityLabel),
    );
    assert.deepEqual(selected, [[system], [weight], [height], [distance]]);
    assert.equal(button(tree, 'Continue').props.disabled, false);
    assert.equal(button(tree, 'Skip'), undefined);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
  }

  check(kg, cm, km, metric);
  await press('Custom');
  check(kg, cm, km);
  await press(kg);
  check(kg, cm, km);
  await press(feet);
  check(kg, feet, km);
  await press(miles);
  check(kg, feet, miles);
  await press(cm);
  check(kg, cm, miles);
  await press(lb);
  check(lb, cm, miles);
  await press(feet);
  check(lb, feet, miles, imperial);
  await press(km);
  check(lb, feet, km);
  await press(cm);
  check(lb, cm, km);
  await press(kg);
  check(kg, cm, km, metric);

  // Two taps before a render must merge into the same draft.
  await act(async () => {
    button(tree, feet).props.onPress();
    button(tree, miles).props.onPress();
  });
  check(kg, feet, miles);
  await press('Continue');
  assertWheel(tree, ['5′', '7″', 'ft/in']);
  assert.doesNotMatch(text(tree), /Preview ends/);
  await press('Back');
  check(kg, feet, miles);
  await press(km);
  assert.doesNotMatch(text(tree), /Preview ends/);
  await press('Back');
  assert.match(text(tree), /What's your number/);
  await press('Back');
  assert.equal(button(tree, 'Other').props.accessibilityState.checked, true);
  await press('Continue');
  await press('Continue');
  check(kg, feet, km);
  await press(imperial);
  check(lb, feet, miles, imperial);
  await press('Custom');
  check(kg, feet, km);
  await press(metric);
  check(kg, cm, km, metric);
  await press('Custom');
  check(kg, feet, km);
  assert.equal(writes, 0);
  assert.deepEqual(navigation, []);
});

test('Height rounds before splitting inches and limits the second wheel at both ends', () => {
  const {
    heightReading,
    changeHeight,
  } = require('../../src/core/measurements');
  const imperial = (mm) => heightReading(mm, 'ft/in');
  const changeFeet = (mm, feet) => changeHeight(mm, 'ft/in', 'major', feet);
  assert.equal(imperial(1820).label, '6 ft 0 in');
  assert.equal(imperial(1000).label, '3 ft 3 in');
  assert.equal(imperial(1000).minorMin, 3);
  assert.equal(imperial(2500).label, '8 ft 2 in');
  assert.equal(imperial(2500).minorMax, 2);
  assert.equal(changeFeet(1829, 3), 1000);
  assert.equal(changeFeet(1700, 8), 2489);
  assert.equal(changeHeight(2464, 'ft/in', 'minor', 2), 2489);
  assert.equal(changeHeight(1709, 'cm', 'major', 250), 2500);
  assert.equal(heightReading(2500, 'cm').minorMax, 0);
  for (let mm = 1000; mm <= 2500; mm++) {
    const { major, minor, minorMin, minorMax } = imperial(mm);
    assert.ok(minorMin <= minor && minor <= minorMax && minor < 12);
    assert.equal(changeFeet(mm, major), mm);
    assert.equal(changeHeight(mm, 'ft/in', 'minor', minor), mm);
  }
});

test('Height follows the active unit, keeps precise edits on Back and opens Current Weight', async () => {
  for (const mode of ['light', 'dark']) {
    const compact = mode === 'dark';
    viewport = compact ? { width: 320, height: 568, fontScale: 1 } : phone;
    const { tree, sheet, press, progress } = await openUnitsStep(mode, 'Other');
    await press('Weight, pounds');
    await press('Continue');

    const wheels = () =>
      sheet.findAllByProps({ accessibilityRole: 'adjustable' });
    const labels = () => wheels().map((node) => node.props.accessibilityLabel);
    const values = () =>
      wheels().map((node) => node.props.accessibilityValue.text);
    const scroll = (i) => wheels()[i].findByType('WheelScrollView');
    const adjust = (i, actionName) =>
      wheels()[i].props.onAccessibilityAction({
        nativeEvent: { actionName },
      });
    const panel = sheet.findByProps({
      title: 'Continue',
      variant: 'primary',
    }).parent;
    const summary = sheet.findByType('ScrollView');
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(progress.props.accessibilityValue.now, 70);
    assert.match(announcements.at(-1), /How tall are you\?/);
    const heading = panel.findByProps({ accessibilityRole: 'header' });
    assert.equal(heading.props.children, 'How tall are you?');
    assert.doesNotMatch(labelsIn(panel), /Scroll or tap/);
    assert.match(labelsIn(summary), /Alex Morgan/);
    assert.match(labelsIn(summary), /Other/);
    assert.doesNotMatch(labelsIn(summary), /170 cm/);
    assertWheel(tree, ['170', '0', 'cm']);
    assert.doesNotMatch(labelsIn(summary), /How tall are you/);
    assert.equal(summary.findAllByType('WheelScrollView').length, 0);
    assert.equal(panel.findAllByType('WheelScrollView').length, 3);
    assert.equal(panel.findAllByType('ScrollView').length, 0);
    assert.equal(
      sheet.findAllByProps({ accessibilityRole: 'radio' }).length,
      0,
    );
    assert.equal(button(tree, 'Continue').props.disabled, false);
    assert.equal(button(tree, 'Skip'), undefined);
    assert.doesNotMatch(text(tree), /Skip|Preview ends/);
    assert.deepEqual(labels(), [
      'Centimeters',
      'Tenths of a centimeter',
      'Height unit',
    ]);
    assert.deepEqual(values(), ['170', '0', 'cm']);
    assert.equal(scroll(0).props.snapToOffsets.length, 151);
    assert.equal(scroll(1).props.snapToOffsets.length, 10);
    assert.equal(scroll(2).props.snapToOffsets.length, 2);
    await act(async () => {
      const wheel = scroll(0).props;
      wheel.onScrollBeginDrag();
      wheel.onScroll({
        nativeEvent: { contentOffset: { y: wheel.snapToOffsets[76] } },
      });
    });
    assertWheel(tree, ['176', '0', 'cm']);
    await act(async () => {
      const wheel = scroll(0).props;
      wheel.onMomentumScrollEnd({
        nativeEvent: { contentOffset: { y: wheel.snapToOffsets[77] } },
      });
      scroll(1).findAllByType('Pressable')[5].props.onPress();
    });
    assertWheel(tree, ['177', '5', 'cm']);
    const unitWheel = scroll(2);
    const centimeters = scroll(0);
    await act(async () => {
      centimeters.props.onScrollBeginDrag();
      unitWheel.findAllByType('Pressable')[1].props.onPress();
    });
    assert.equal(scroll(2), unitWheel);
    assert.notEqual(scroll(0), centimeters);
    assert.equal(scroll(0).props.snapToOffsets.length, 6);
    assert.equal(scroll(1).props.snapToOffsets.length, 12);
    assert.deepEqual(values(), ['5′', '10″', 'ft/in']);
    assertWheel(tree, ['5′', '10″', 'ft/in']);
    await act(async () => adjust(2, 'decrement'));
    assert.deepEqual(values(), ['177', '5', 'cm']);
    assertWheel(tree, ['177', '5', 'cm']);
    await press('Back');
    await press('Height, feet and inches');
    await press('Continue');
    assert.deepEqual(labels(), ['Feet', 'Inches', 'Height unit']);
    assert.deepEqual(values(), ['5′', '10″', 'ft/in']);
    assertWheel(tree, ['5′', '10″', 'ft/in']);
    assert.equal(button(tree, 'Skip'), undefined);
    await act(async () => adjust(1, 'activate'));
    await press('Back');
    await press('Metric');
    await press('Continue');
    assertWheel(tree, ['177', '5', 'cm']);
    await press('Back');
    await press('Custom');
    await press('Continue');
    await act(async () => {
      adjust(0, 'increment');
      adjust(1, 'decrement');
    });
    assert.deepEqual(values(), ['6′', '9″', 'ft/in']);
    assertWheel(tree, ['6′', '9″', 'ft/in']);
    await press('Continue');
    assertWheel(tree, ['165', '3', 'lb']);
    assert.match(text(tree), /6 ft 9 in/);
    await press('Back');
    await act(async () => adjust(1, 'decrement'));
    assert.doesNotMatch(text(tree), /Preview ends/);
    await press('Back');
    await press('Height, centimeters');
    await press('Continue');
    assertWheel(tree, ['203', '2', 'cm']);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(writes, 0);
    assert.deepEqual(navigation, []);
  }
});

test('Changing the unit on Height updates just the Height row and the matching preset', async () => {
  const { tree, sheet, press, progress } = await openUnitsStep(
    'light',
    'Other',
  );
  const unit = () => sheet.findByProps({ accessibilityLabel: 'Height unit' });
  const selected = () =>
    sheet
      .findAllByProps({ accessibilityRole: 'radio' })
      .filter((node) => node.props.accessibilityState.checked)
      .map((node) => node.props.accessibilityLabel);
  await press('Imperial');
  await press('Continue');
  assert.equal(unit().props.accessibilityValue.text, 'ft/in');
  await press('Continue');
  assertWheel(tree, ['165', '3', 'lb']);
  await press('Back');
  await act(async () => {
    const wheel = unit().findByType('WheelScrollView').props;
    wheel.onScrollBeginDrag();
    wheel.onMomentumScrollEnd({
      nativeEvent: { contentOffset: { y: wheel.snapToOffsets[0] } },
    });
  });
  assert.equal(progress.props.accessibilityValue.now, 70);
  assertWheel(tree, ['170', '0', 'cm']);
  assert.doesNotMatch(text(tree), /Preview ends|Skip/);
  await press('Back');
  assert.deepEqual(selected(), [
    'Custom',
    'Weight, pounds',
    'Height, centimeters',
    'Distance, miles',
  ]);
  await press('Continue');
  assert.equal(unit().props.accessibilityValue.text, 'cm');
  await act(async () =>
    unit().props.onAccessibilityAction({
      nativeEvent: { actionName: 'increment' },
    }),
  );
  assertWheel(tree, ['5′', '7″', 'ft/in']);
  await act(async () => {
    assert.equal(hardwareBack(), true);
  });
  assert.deepEqual(selected(), [
    'Imperial',
    'Weight, pounds',
    'Height, feet and inches',
    'Distance, miles',
  ]);
  assert.equal(tree.root.findByType(BottomSheet), sheet);
  assert.equal(writes, 0);
  assert.deepEqual(navigation, []);
});

test('Current Weight limits tenths and preserves the measurement across unit changes', () => {
  const {
    weightReading,
    changeWeight,
  } = require('../../src/core/measurements');
  const {
    startPreview,
  } = require('../../src/features/onboarding/setupDraft.ts');
  const sampleWeightKg = startPreview('New', 'currentWeight').draft.weightKg;
  const pounds = (kg) => weightReading(kg, 'lb');
  assert.equal(weightReading(sampleWeightKg, 'kg').label, '75 kg');
  assert.equal(pounds(sampleWeightKg).label, '165.3 lb');
  assert.equal(pounds(88.7).label, '195.6 lb');
  assert.equal(pounds(30).label, '66.1 lb');
  assert.equal(pounds(30).minorMin, 1);
  assert.equal(pounds(200).label, '440.9 lb');
  assert.equal(weightReading(200, 'kg').minorMax, 0);
  assert.equal(changeWeight(88.7, 'kg', 'major', 200), 200);
  assert.equal(changeWeight(117 * 0.45359237, 'lb', 'major', 66), 30);
  for (let tenths = 661; tenths <= 4409; tenths++) {
    const kg = changeWeight(
      changeWeight(sampleWeightKg, 'lb', 'major', Math.floor(tenths / 10)),
      'lb',
      'minor',
      tenths % 10,
    );
    assert.ok(kg >= 30 && kg <= 200);
    assert.equal(pounds(kg).label, tenths / 10 + ' lb');
    for (const unit of ['kg', 'lb']) {
      const { major, minor, minorMin, minorMax } = weightReading(kg, unit);
      assert.ok(minorMin <= minor && minor <= minorMax && minor < 10);
      assert.equal(changeWeight(kg, unit, 'major', major), kg);
      assert.equal(changeWeight(kg, unit, 'minor', minor), kg);
    }
  }
});

test('Current Weight shares the sheet and updates only Weight in the Units draft', async () => {
  for (const mode of ['light', 'dark']) {
    const compact = mode === 'dark';
    viewport = compact ? { width: 320, height: 568, fontScale: 1 } : phone;
    const { tree, sheet, press, progress } = await openUnitsStep(mode, 'Other');
    await press('Continue');
    await press('Continue');

    const wheels = () =>
      sheet.findAllByProps({ accessibilityRole: 'adjustable' });
    const values = () =>
      wheels().map((node) => node.props.accessibilityValue.text);
    const scroll = (i) => wheels()[i].findByType('WheelScrollView');
    const tap = (i, row) =>
      scroll(i).findAllByType('Pressable')[row].props.onPress();
    const profile = sheet.findByType('ScrollView');
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(progress.props.accessibilityValue.now, 80);
    assert.match(announcements.at(-1), /What's your weight\?/);
    assert.doesNotMatch(text(tree), /Skip|Preview ends/);
    assert.match(labelsIn(profile), /Alex Morgan/);
    assert.match(labelsIn(profile), /Other/);
    assert.match(labelsIn(profile), /\d+ yrs?/);
    assert.doesNotMatch(labelsIn(profile), /75 kg/);
    assert.deepEqual(
      profile.findByProps({ accessibilityLabel: '170 cm' }).props.style,
      profile.findByProps({ accessibilityLabel: 'Other' }).props.style,
    );
    assert.equal(profile.findAllByType('WheelScrollView').length, 0);
    assert.deepEqual(
      wheels().map((node) => node.props.accessibilityLabel),
      ['Kilograms', 'Tenths of a kilogram', 'Weight unit'],
    );
    assert.deepEqual(values(), ['75', '0', 'kg']);
    assert.equal(scroll(0).props.snapToOffsets.length, 171);
    await act(async () => {
      const wheel = scroll(0).props;
      wheel.onScrollBeginDrag();
      wheel.onMomentumScrollEnd({
        nativeEvent: { contentOffset: { y: wheel.snapToOffsets[58] } },
      });
      tap(1, 7);
    });
    assertWheel(tree, ['88', '7', 'kg']);
    assert.doesNotMatch(labelsIn(profile), /88\.7 kg/);
    const unitWheel = scroll(2);
    await act(async () => tap(2, 1));
    assert.equal(scroll(2), unitWheel);
    assert.equal(scroll(0).props.snapToOffsets.length, 375);
    assert.deepEqual(values(), ['195', '6', 'lb']);
    assert.doesNotMatch(labelsIn(profile), /195\.6 lb/);
    assert.match(labelsIn(profile), /170 cm/);
    await press('Back');
    assert.equal(progress.props.accessibilityValue.now, 70);
    assertWheel(tree, ['170', '0', 'cm']);
    await press('Back');
    assert.deepEqual(
      sheet
        .findAllByProps({ accessibilityRole: 'radio' })
        .filter((node) => node.props.accessibilityState.checked)
        .map((node) => node.props.accessibilityLabel),
      [
        'Custom',
        'Weight, pounds',
        'Height, centimeters',
        'Distance, kilometers',
      ],
    );
    await press('Continue');
    await press('Continue');
    assert.deepEqual(values(), ['195', '6', 'lb']);
    assert.deepEqual(
      wheels().map((node) => node.props.accessibilityLabel),
      ['Pounds', 'Tenths of a pound', 'Weight unit'],
    );
    await press('Continue');
    assert.match(text(tree), /How active are you\?/);
    assert.match(text(tree), /195\.6 lb/);
    await press('Back');
    assert.deepEqual(values(), ['195', '6', 'lb']);
    await act(async () =>
      wheels()[2].props.onAccessibilityAction({
        nativeEvent: { actionName: 'decrement' },
      }),
    );
    assert.doesNotMatch(text(tree), /Preview ends/);
    assert.deepEqual(values(), ['88', '7', 'kg']);
    await act(async () => tap(2, 1));
    await act(async () => {
      scroll(1).props.onScrollBeginDrag();
      tap(0, 0);
    });
    assert.deepEqual(values(), ['66', '6', 'lb']);
    assert.equal(scroll(1).props.snapToOffsets.length, 9);
    assert.equal(
      scroll(1).props.contentOffset.y,
      scroll(1).props.snapToOffsets[5],
    );
    await act(async () => tap(1, 0));
    assertWheel(tree, ['66', '1', 'lb']);
    assert.equal(writes, 0);
    assert.deepEqual(navigation, []);
  }
});

test('Activity Level requires one visual card and preserves the draft on Back', async () => {
  for (const mode of ['light', 'dark']) {
    viewport =
      mode === 'dark' ? { width: 320, height: 568, fontScale: 1 } : phone;
    const { tree, sheet, press, progress } = await openUnitsStep(
      mode,
      'Female',
    );
    await press('Continue');
    await press('Continue');
    await press('Continue');
    const group = () => sheet.findByProps({ accessibilityRole: 'radiogroup' });
    const cards = () => group().findAllByProps({ accessibilityRole: 'radio' });
    const selected = () =>
      cards().filter((card) => card.props.accessibilityState.checked);
    const choose = (i) => press(cards()[i].props.accessibilityLabel);
    const panel = sheet.findByProps({
      title: 'Continue',
      variant: 'primary',
    }).parent;
    const scroll = panel.findByType('ScrollView');
    assert.equal(
      scroll.findByProps({ accessibilityRole: 'radiogroup' }),
      group(),
    );
    assert.equal(
      scroll.findAllByProps({ accessibilityRole: 'progressbar' }).length,
      0,
    );
    assert.equal(scroll.findAllByProps({ title: 'Continue' }).length, 0);
    assert.equal(sheet.findAllByType('WheelScrollView').length, 0);
    assert.equal(sheet.findAllByType('TextInput').length, 0);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(progress.props.accessibilityValue.now, 90);
    assert.match(announcements.at(-1), /How active are you\?/);
    assert.equal(group().props.accessibilityLabel, 'Activity level');
    assert.equal(group().props.style.gap, 4);
    assert.ok(
      cards().every(
        (card) =>
          card.findByType('AnimatedView').props.style.borderColor ===
          'transparent',
      ),
    );
    assert.equal(button(tree, 'Skip'), undefined);
    assert.doesNotMatch(text(tree), /Skip|Preview ends/);
    const profile = sheet
      .findAllByType('ScrollView')
      .find((node) => node !== scroll);
    for (const label of ['Alex Morgan', 'Female', '170 cm', '75 kg']) {
      assert.ok(labelsIn(profile).split('\n').includes(label));
    }
    if (mode === 'dark') {
      // On narrow screens the measurement pair can wrap below age and sex.
      const layout = (height) => ({ nativeEvent: { layout: { height } } });
      await act(async () => profile.props.onLayout(layout(96)));
      await act(async () => profile.children[0].props.onLayout(layout(134)));
      assert.ok(profile.props.style.minHeight >= 134);
    }
    const items = [
      ['Sedentary', 'computer', '<3K steps', 'under 3,000'],
      ['Light', 'directions_car', '3–7K steps', '3,000 to 7,000'],
      ['Active', 'directions_walk', '7–10K steps', '7,000 to 10,000'],
      ['Very Active', 'directions_run', '10K+ steps', '10,000 steps or more'],
      ['Dynamic', 'directions_bike', '5–20K steps', '5,000 to 20,000'],
    ];
    assert.equal(cards().length, items.length);
    for (const [index, card] of cards().entries()) {
      const [label, icon, steps, spoken] = items[index];
      const [title, badge, description] = labelsIn(card).split('\n');
      assert.equal(title, label);
      assert.equal(badge, steps);
      assert.ok(description);
      assert.ok(
        card.props.accessibilityLabel.startsWith(label + ', ' + spoken),
      );
      assert.ok(
        card.props.accessibilityLabel.endsWith('per day. ' + description),
      );
      assert.equal(
        require('node:path').basename(card.findByType('Image').props.source),
        icon + '.png',
      );
    }
    assert.equal(selected().length, 0);
    assert.equal(button(tree, 'Continue').props.disabled, true);
    await press('Continue');
    assert.doesNotMatch(text(tree), /Preview ends/);
    for (const i of [0, 1, 2, 3, 4, 4]) {
      await choose(i);
      assert.deepEqual(selected(), [cards()[i]]);
      assert.equal(button(tree, 'Continue').props.disabled, false);
      const icons = cards()[i].findAllByType('Image');
      assert.equal(icons.length, 2);
      assert.equal(icons[0].props.style.tintColor, theme.colors.accent);
      assert.equal(icons[1].props.style.tintColor, theme.colors.onAccent);
      assert.equal(
        cards()[i].findByType('AnimatedView').props.style.minHeight,
        60,
      );
      assert.doesNotMatch(text(tree), /Preview ends/);
    }
    await press('Back');
    assert.equal(progress.props.accessibilityValue.now, 80);
    assert.equal(sheet.findByType('ScrollView').props.style.minHeight, 0);
    await act(async () =>
      sheet
        .findByProps({ accessibilityLabel: 'Kilograms' })
        .props.onAccessibilityAction({
          nativeEvent: { actionName: 'increment' },
        }),
    );
    await press('Continue');
    assert.deepEqual(selected(), [cards()[4]]);
    assert.match(text(tree), /76 kg/);
    await press('Continue');
    assert.match(text(tree), /What's your goal\?/);
    assert.equal(progress.props.accessibilityValue.now, 100);
    assert.doesNotMatch(text(tree), /Preview ends/);
    await press('Back');
    assert.equal(progress.props.accessibilityValue.now, 90);
    assert.deepEqual(selected(), [cards()[4]]);
    await choose(2);
    assert.doesNotMatch(text(tree), /Preview ends/);
    assert.deepEqual(selected(), [cards()[2]]);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(writes, 0);
    assert.deepEqual(navigation, []);
  }
});

test('Goal keeps one choice through activity edits and opens the ring in the same sheet', async () => {
  for (const mode of ['light', 'dark']) {
    viewport =
      mode === 'dark' ? { width: 320, height: 568, fontScale: 1.3 } : phone;
    const { tree, sheet, press, progress } = await openUnitsStep(
      mode,
      'Female',
    );
    await press('Imperial');
    await press('Continue');
    await press('Continue');
    await press('Continue');
    const panel = sheet.findByProps({
      title: 'Continue',
      variant: 'primary',
    }).parent;
    const list = () => panel.findByType('ScrollView');
    const cards = () => list().findAllByProps({ accessibilityRole: 'radio' });
    const select = (i) => press(cards()[i].props.accessibilityLabel);
    const checked = () =>
      cards().filter((node) => node.props.accessibilityState.checked);
    const activityList = list();
    await select(4);
    await press('Continue');
    const goalList = list();
    assert.notEqual(goalList, activityList);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(
      panel.findByProps({ accessibilityRole: 'progressbar' }),
      progress,
    );
    assert.equal(progress.props.accessibilityValue.now, 100);
    assert.equal(goalList.findAllByProps({ title: 'Continue' }).length, 0);
    assert.equal(
      goalList.findByProps({ accessibilityRole: 'radiogroup' }).props
        .accessibilityLabel,
      'Weight goal',
    );
    assert.match(announcements.at(-1), /What's your goal\?/);
    assert.doesNotMatch(text(tree), /Skip|Preview ends/);
    assert.equal(button(tree, 'Skip'), undefined);
    assert.equal(sheet.findAllByType('WheelScrollView').length, 0);
    assert.equal(sheet.findAllByType('TextInput').length, 0);
    const summary = sheet
      .findAllByType('ScrollView')
      .find((node) => node !== goalList);
    for (const label of [
      'Alex Morgan',
      'Female',
      '5 ft 7 in',
      '165.3 lb',
      'Dynamic',
    ]) {
      assert.ok(labelsIn(summary).split('\n').includes(label));
    }
    if (mode === 'dark') {
      await act(async () =>
        summary.props.onLayout({ nativeEvent: { layout: { height: 145 } } }),
      );
    }
    const badgeSize = (label) => {
      const badge = summary.findByProps({ accessibilityLabel: label });
      return {
        font: style(badge.findByType('Text').props.style).fontSize,
        height: badge.props.style.minHeight,
        icon: badge.findAllByType('Image')[0]?.props.style.height,
      };
    };
    assert.deepEqual(badgeSize('5 ft 7 in'), badgeSize('Dynamic'));
    assert.deepEqual(badgeSize('165.3 lb'), badgeSize('Dynamic'));
    assert.deepEqual(badgeSize('Dynamic'), badgeSize('Female'));
    assert.deepEqual(badgeSize('Dynamic'), {
      font: 15,
      height: 40,
      icon: mode === 'light' ? 20 : undefined,
    });
    const basename = require('node:path').basename;
    const options = [
      ['Lose Weight', 'trending_down'],
      ['Maintain', 'trending_flat'],
      ['Gain Weight', 'trending_up'],
    ];
    assert.equal(cards().length, options.length);
    assert.equal(
      goalList.findByProps({ accessibilityRole: 'radiogroup' }).props.style.gap,
      4,
    );
    assert.ok(
      cards().every((card) => {
        const row = card.findByType('AnimatedView').props.style;
        return (
          row.minHeight === 60 &&
          row.backgroundColor === 'transparent' &&
          row.borderColor === 'transparent'
        );
      }),
    );
    for (const [i, card] of cards().entries()) {
      const [title, description] = labelsIn(card).split('\n');
      assert.equal(title, options[i][0]);
      assert.ok(description);
      assert.equal(card.props.accessibilityLabel, title + ', ' + description);
      assert.equal(
        basename(card.findByType('Image').props.source),
        options[i][1] + '.png',
      );
    }
    assert.equal(checked().length, 0);
    assert.equal(button(tree, 'Continue').props.disabled, true);
    await press('Continue');
    assert.doesNotMatch(text(tree), /Preview ends/);
    for (const i of [0, 1, 2, 2]) {
      await select(i);
      assert.deepEqual(checked(), [cards()[i]]);
      assert.equal(list(), goalList);
      assert.deepEqual(
        cards().map(
          (card) => card.findByType('AnimatedView').props.style.backgroundColor,
        ),
        cards().map((_, index) =>
          index === i ? theme.colors.selectionTint : 'transparent',
        ),
      );
      assert.equal(
        basename(cards()[i].findAllByType('Image')[1].props.source),
        'check.png',
      );
      assert.equal(button(tree, 'Continue').props.disabled, false);
      assert.doesNotMatch(text(tree), /Preview ends/);
    }
    await act(async () => {
      assert.equal(hardwareBack(), true);
    });
    assert.equal(progress.props.accessibilityValue.now, 90);
    assert.deepEqual(checked(), [cards()[4]]);
    await select(2);
    await press('Continue');
    assert.equal(progress.props.accessibilityValue.now, 100);
    assert.match(labelsIn(summary), /Active/);
    assert.doesNotMatch(labelsIn(summary), /Dynamic/);
    assert.deepEqual(checked(), [cards()[2]]);
    const primary = button(tree, 'Continue');
    await press('Continue');
    assert.ok(tree.root.findByType(BottomSheet) === sheet);
    assert.ok(button(tree, 'Go to Home') === primary);
    assert.match(text(tree), /Congratulations!/);
    assert.equal(sheet.props.immersive, true);
    assert.doesNotMatch(
      text(tree),
      /Gain Weight|Active|5 ft 7 in|165\.3 lb|100%/,
    );
    assert.doesNotMatch(text(tree), /Skip|example\.com|samplepass|123456/);
    assert.equal(
      sheet.findAllByProps({ accessibilityRole: 'progressbar' }).length,
      1,
    );
    const ring = sheet.findByProps({ accessibilityLabel: 'Setup checks' });
    assert.deepEqual(ring.props.accessibilityValue, {
      min: 0,
      max: 10,
      now: 10,
      text: '10 of 10 steps checked',
    });
    await act(async () => assert.equal(hardwareBack(), true));
    assert.deepEqual(checked(), [cards()[2]]);
    await select(1);
    assert.doesNotMatch(text(tree), /Preview ends/);
    assert.deepEqual(checked(), [cards()[1]]);
    assert.equal(tree.root.findByType(BottomSheet), sheet);
    assert.equal(writes, 0);
    assert.deepEqual(navigation, []);
    await press('Continue');
    assert.match(text(tree), /Congratulations!/);
    assert.doesNotMatch(text(tree), /Maintain/);
    await press('Go to Home');
    assert.deepEqual(navigation.splice(0), [['replace', '/home']]);
  }
});

// A fresh route simulates a JS restart while the device adapter keeps its one sample draft.
function freshPreview() {
  for (const target of [
    '../../src/app/onboarding-preview.tsx',
    '../../src/features/onboarding/preview/OnboardingPreview.tsx',
  ]) {
    delete require.cache[require.resolve(target)];
  }
  return require('../../src/app/onboarding-preview.tsx').default;
}
async function previewTree() {
  const tree = await render(freshPreview());
  const press = async (label) => {
    const item = button(tree, label);
    assert.ok(item, label);
    assert.ok(!item.props.disabled, label);
    await act(async () => item.props.onPress());
  };
  const change = (value) =>
    act(async () =>
      tree.root.findByType('TextInput').props.onChangeText(value),
    );
  const progress = () =>
    tree.root.findByProps({ accessibilityRole: 'progressbar' }).props
      .accessibilityValue.now;
  return { tree, press, change, progress };
}

test('Appearance opens the dev launcher, while Welcome and release never hydrate or write onboarding drafts', async () => {
  const home = await render(Home);
  await act(async () => button(home, 'Onboarding preview').props.onPress());
  assert.deepEqual(navigation, [['push', '/onboarding-preview']]);
  await render(require('../../src/app/index.tsx').default);
  await render(Email);
  assert.equal(draftReads, 0);
  globalThis.__DEV__ = false;
  for (const Page of [
    Home,
    freshPreview(),
    require('../../src/app/index.tsx').default,
  ]) {
    let tree;
    await act(async () => {
      tree = create(React.createElement(Page));
    });
    trees.push(tree);
    assert.equal(tree.toJSON(), null);
  }
  assert.equal(draftReads, 0);
  assert.deepEqual(draftOperations, []);
});

test('temporary direct entry follows visible steps, fixed sheet and CTA, and Android Back exits without auth', async () => {
  const { tree, press, progress } = await previewTree();
  assert.ok(button(tree, 'Start setup · 10 steps'));
  assert.equal(draftReads, 1);
  await press('Partial');
  assert.ok(button(tree, 'Start setup · 9 steps'));
  assert.ok(button(tree, 'Already provided, Username'));
  assert.ok(button(tree, 'Username'));
  assert.ok(!button(tree, 'Mobile number'));
  await press('Sex');
  const sheet = tree.root.findByType(BottomSheet);
  const next = button(tree, 'Continue');
  assert.equal(progress(), 44);
  assert.equal(next.props.disabled, true);
  await press('Female');
  await press('Continue');
  assert.equal(progress(), 56);
  assert.match(text(tree), /Choose your units/);
  assert.ok(tree.root.findByType(BottomSheet) === sheet);
  assert.ok(button(tree, 'Continue') === next);
  assert.ok(!button(tree, 'Skip'));
  await act(async () => assert.equal(hardwareBack(), true));
  assert.equal(progress(), 44);
  await press('Exit preview');
  await press('Partial');
  await press('Already provided, Both');
  assert.ok(!button(tree, 'Username'));
  assert.ok(button(tree, 'Start setup · 8 steps'));
  await press('Start setup · 8 steps');
  assert.match(text(tree), /@alex_29/);
  assert.equal(progress(), 13);
  await press('Back');
  await press('Ready');
  assert.ok(!button(tree, 'Sex'));
  await press('Start setup · 5 steps');
  assert.equal(progress(), 20);
  await act(async () => assert.equal(hardwareBack(), true));
  assert.match(text(tree), /Onboarding preview/);
  assert.deepEqual(draftOperations, []);
  assert.deepEqual(navigation, []);
});

test('on-device signup keeps auth and mobile private, then foreground and cold resume use the latest setup answers', async () => {
  const { tree, press, change, progress } = await previewTree();
  await press('Device');
  await press('Sign up');
  await change('demo@example.com');
  await press('Continue');
  await change('123456');
  await press('Continue');
  await change('samplepass');
  assert.equal(deviceDraft, null);
  const sheet = tree.root.findByType(BottomSheet);
  await press('Continue');
  assert.equal(progress(), 10);
  await change('alex_29');
  await press('Continue');
  await change('Sam Lane');
  await act(async () => appStateChange('background'));
  assert.equal(JSON.parse(deviceDraft).draft.fullName, 'Sam Lane');
  await act(async () => appStateChange('active'));
  await press('Continue');
  await act(async () =>
    sheet
      .findByProps({ accessibilityLabel: 'Day' })
      .props.onAccessibilityAction({
        nativeEvent: { actionName: 'increment' },
      }),
  );
  await press('Continue');
  await press('Female');
  await press('Continue');
  await change('1234567890');
  await press('Continue');
  assert.equal(progress(), 60);
  assert.match(announcements.at(-1), /Local draft on/);
  assert.doesNotMatch(
    announcements.join(' '),
    /Nothing will be saved|1234567890/,
  );
  assert.ok(tree.root.findByType(BottomSheet) === sheet);
  await press('Imperial');
  await press('Continue');
  await press('Continue');
  assert.equal(progress(), 80);
  assert.doesNotMatch(
    draftOperations.join(' '),
    /demo@example|123456|samplepass|mobileNumber":|email":|password":|code":/i,
  );
  await press('Exit preview');
  const cold = await previewTree();
  await cold.press('Resume · Current weight');
  assert.equal(cold.progress(), 80);
  assert.match(text(cold.tree), /Sam Lane/);
  assertWheel(cold.tree, ['165', '3', 'lb']);
  await cold.press('Back');
  await cold.press('Back');
  await cold.press('Back');
  assert.equal(cold.progress(), 50);
  assert.equal(cold.tree.root.findByType('TextInput').props.value, '');
  await cold.press('Exit preview');
  assert.ok(button(cold.tree, 'Resume · Current weight'));
  await cold.press('Clear draft');
  await cold.press('Cancel');
  assert.ok(deviceDraft);
  await cold.press('Clear draft');
  await cold.press('Delete draft');
  assert.equal(deviceDraft, null);
  assert.ok(!button(cold.tree, 'Resume · Current weight'));
  assert.equal(writes, 0);
});

test('editing a previous name redirects to the first invalid step without losing later progress or a separate temporary run', async () => {
  const { tree, press, change, progress } = await previewTree();
  await press('Device');
  await press('Current weight');
  assert.equal(progress(), 80);
  for (let i = 0; i < 6; i++) await press('Back');
  assert.equal(progress(), 20);
  await change('');
  await press('Exit preview');
  assert.ok(button(tree, 'Resume · Full name'));
  const before = deviceDraft;
  await press('Goal');
  await press('Maintain, Keep my weight steady.');
  await press('Continue');
  assert.equal(deviceDraft, before);
  await press('Go to Home');
  assert.match(text(tree), /Preview complete/);
  assert.equal(deviceDraft, before);
  await press('Resume · Full name');
  assert.equal(button(tree, 'Continue').props.disabled, true);
  await change('Sam Lane');
  await press('Exit preview');
  await press('Resume · Current weight');
  assert.equal(progress(), 80);
  assert.match(text(tree), /Sam Lane/);
  await press('Continue');
  await press(
    'Active, 7,000 to 10,000 steps per day. I move and exercise regularly.',
  );
  await press('Continue');
  assert.equal(progress(), 100);
  assert.equal(button(tree, 'Continue').props.disabled, true);
  await press('Maintain, Keep my weight steady.');
  await press('Continue');
  assert.match(text(tree), /Opening Home clears this sample draft/);
  assert.ok(deviceDraft);
  assert.equal(JSON.parse(deviceDraft).furthest, 'goal');
  await press('Go to Home');
  assert.equal(deviceDraft, null);
  assert.match(text(tree), /Preview complete. No account was created/);
  assert.deepEqual(navigation, [
    ['push', '/home'],
    ['push', '/home'],
  ]);
  assert.doesNotMatch(text(tree), /Resume/);
  assert.ok(button(tree, 'Off').props.accessibilityState.checked);
});

test('login preview does not start a device draft even with Device selected', async () => {
  const { tree, press, change } = await previewTree();
  await press('Device');
  await press('Log in');
  await change('demo@example.com');
  await press('Continue');
  assert.equal(tree.root.findAllByType('TextInput').length, 2);
  await act(async () =>
    tree.root.findAllByType('TextInput')[1].props.onChangeText('sample'),
  );
  await press('Log In');
  assert.match(text(tree), /No login was attempted/);
  await press('Back');
  await press('Back');
  assert.match(text(tree), /Onboarding preview/);
  assert.deepEqual(draftOperations, []);
});

test('a configured direct launch goes straight to the chosen sample step and keeps an existing draft isolated', async () => {
  const {
    appConfig,
  } = require('../../src/features/onboarding/preview/appConfig.ts');
  const {
    startPreview,
  } = require('../../src/features/onboarding/setupDraft.ts');
  const {
    encodeCheckpoint,
  } = require('../../src/features/onboarding/preview/checkpoint.ts');
  const path = require.resolve('../../src/app/index.tsx');
  const before = appConfig.startAt;
  const existing = encodeCheckpoint(startPreview('Both', 'goal'));
  deviceDraft = existing;
  assert.equal(before, 'welcome');
  try {
    appConfig.startAt = 'height';
    freshPreview();
    delete require.cache[path];
    const tree = await render(require(path).default);
    assert.match(text(tree), /How tall are you/);
    assert.equal(
      tree.root.findByProps({ accessibilityRole: 'progressbar' }).props
        .accessibilityValue.now,
      70,
    );
    await act(async () => button(tree, 'Continue').props.onPress());
    await act(async () => button(tree, 'Exit preview').props.onPress());
    assert.ok(button(tree, 'Resume · Goal'));
    assert.equal(deviceDraft, existing);
    assert.deepEqual(draftOperations, []);
  } finally {
    appConfig.startAt = before;
    delete require.cache[path];
  }
});
test('ring shortcut reflects each profile, respects reduced motion and keeps setup questions separate', async () => {
  for (const [mode, count] of [
    ['New', 10],
    ['Partial', 9],
    ['Both', 8],
    ['Ready', 5],
  ]) {
    reducedMotion = mode === 'Ready';
    fades.length = 0;
    const { tree, press } = await previewTree();
    if (mode === 'Both') {
      await press('Partial');
      await press('Already provided, Both');
    } else await press(mode);
    await press('Setup progress');
    const ring = tree.root.findByProps({ accessibilityLabel: 'Setup checks' });
    assert.equal(ring.props.accessibilityValue.now, count);
    assert.equal(ring.props.accessibilityValue.max, count);
    assert.match(text(tree), /Congratulations!/);
    assert.doesNotMatch(text(tree), /100%|of \d+ steps/);
    assert.equal(ring.props.style.width, 116);
    assert.equal(ring.props.style.height, 116);
    assert.equal(
      ring
        .findAllByType('View')
        .filter((node) => style(node.props.style).borderWidth === 6).length,
      1,
    );
    assert.equal(ring.findAllByProps({ name: 'check' }).length, 1);
    const burst = ring.findAllByProps({ pointerEvents: 'none' });
    assert.equal(burst.length, reducedMotion ? 0 : 1);
    if (!reducedMotion) {
      assert.equal(burst[0].children.length, 16);
      const reveal = fades.findLastIndex(
        (f) => f.toValue === 1 && f.duration === foundation.motion.progress,
      );
      assert.ok(reveal >= 0);
      const celebrate = fades.findLastIndex(
        (f) =>
          f.toValue === 1 && f.duration === foundation.motion.stepEnter * 4,
      );
      assert.ok(celebrate > reveal);
      assert.equal(fades[celebrate].useNativeDriver, true);
    }
    assert.ok(!button(tree, 'Skip'));
    assert.ok(!button(tree, 'Continue'));
    assert.equal(
      fades.some(
        (f) => f.toValue === 1 && f.duration === foundation.motion.progress,
      ),
      !reducedMotion,
    );
    await press('Back');
    assert.match(text(tree), /What's your goal/);
    assert.equal(
      tree.root.findByProps({ accessibilityLabel: 'Onboarding progress' }).props
        .accessibilityValue.now,
      100,
    );
    await press('Lose Weight, Gradually lose weight.');
    await press('Continue');
    assert.match(text(tree), /Congratulations!/);
    assert.doesNotMatch(text(tree), /Lose Weight/);
    await press('Go to Home');
    assert.match(text(tree), /Preview complete/);
    assert.deepEqual(navigation.splice(0), [['push', '/home']]);
    assert.deepEqual(draftOperations, []);
  }
});

test('an incomplete ring never celebrates or announces all checks', async () => {
  const {
    SetupRing,
  } = require('../../src/features/onboarding/components/SetupRing.tsx');
  const tree = await render(() =>
    React.createElement(SetupRing, {
      checked: 4,
      total: 5,
      title: 'Congratulations!',
    }),
  );
  const ring = tree.root.findByProps({ accessibilityLabel: 'Setup checks' });
  assert.equal(ring.props.accessibilityValue.text, '4 of 5 steps checked');
  assert.match(text(tree), /80%/);
  assert.equal(ring.findAllByProps({ name: 'check' }).length, 0);
  assert.equal(ring.findAllByProps({ pointerEvents: 'none' }).length, 0);
});

test('leaving the ring preserves the last question and resume never bypasses Goal or grants an account', async () => {
  const { tree, press } = await previewTree();
  await press('Device');
  await press('Ready');
  await press('Setup progress');
  assert.equal(JSON.parse(deviceDraft).furthest, 'goal');
  await press('Exit preview');
  assert.ok(deviceDraft);
  await press('Resume · Goal');
  assert.match(text(tree), /What's your goal/);
  await press('Continue');
  assert.equal(
    tree.root.findByProps({ accessibilityLabel: 'Setup checks' }).props
      .accessibilityValue.text,
    '5 of 5 steps checked',
  );
  await press('Go to Home');
  assert.equal(deviceDraft, null);
  assert.deepEqual(navigation, [['push', '/home']]);
});

test('Home is an empty themed preview, wired to system Back and protected in release', async () => {
  const BlankHome = require('../../src/app/home.tsx').default;
  for (const mode of ['light', 'dark']) {
    const tree = await render(BlankHome, { mode });
    const canvas = tree.root.findByProps({ accessibilityLabel: 'Home' });
    assert.equal(canvas.children.length, 0);
    assert.equal(
      style(canvas.props.style).backgroundColor,
      theme.colors.canvas,
    );
    assert.equal(text(tree), '');
    assert.ok(!tree.root.findAllByType('Pressable').length);
    canGoBack = mode === 'dark';
    await act(async () => assert.equal(hardwareBack(), true));
  }
  assert.deepEqual(navigation, [['replace', '/welcome'], ['back']]);
  assert.equal(draftReads, 0);
  assert.equal(writes, 0);
  globalThis.__DEV__ = false;
  let root;
  await act(async () => {
    root = create(React.createElement(BlankHome));
  });
  trees.push(root);
  assert.equal(root.toJSON(), null);
});

test('Go to Home waits for the local draft to clear, blocks repeat taps and allows retry', async () => {
  const { tree, press } = await previewTree();
  await press('Device');
  await press('Setup progress');
  let reject;
  beforeDraftDelete = () =>
    new Promise((_, fail) => {
      reject = fail;
    });
  const primary = button(tree, 'Go to Home');
  await act(async () => {
    primary.props.onPress();
    primary.props.onPress();
  });
  assert.equal(primary.props.disabled, true);
  assert.equal(primary.props.accessibilityState.busy, true);
  assert.deepEqual(navigation, []);
  await act(async () => reject(new Error('storage unavailable')));
  assert.match(text(tree), /Could not clear/);
  assert.deepEqual(navigation, []);
  assert.ok(deviceDraft);
  beforeDraftDelete = undefined;
  await press('Retry');
  assert.deepEqual(navigation, [['push', '/home']]);
  assert.equal(deviceDraft, null);
  assert.equal(draftOperations.filter((op) => op === null).length, 1);
});

test('leaving the preview during cleanup prevents a late Home redirect', async () => {
  const { tree, press } = await previewTree();
  await press('Device');
  await press('Setup progress');
  let finishDelete;
  beforeDraftDelete = () =>
    new Promise((resolve) => {
      finishDelete = resolve;
    });
  await press('Go to Home');
  assert.equal(button(tree, 'Go to Home').props.accessibilityState.busy, true);
  await press('Exit preview');
  await act(async () => finishDelete());
  assert.deepEqual(navigation, []);
  assert.equal(deviceDraft, null);
  assert.match(text(tree), /Onboarding preview/);
});

function setupActions(tree) {
  const press = async (label) => {
    const action = button(tree, label);
    assert.ok(action, label);
    assert.ok(
      !action.props.disabled && !action.props.accessibilityState?.disabled,
      label,
    );
    await act(async () => action.props.onPress());
  };
  const progress = () =>
    tree.root.findByProps({ accessibilityLabel: 'Onboarding progress' }).props
      .accessibilityValue.now;
  const checked = (label) =>
    button(tree, label).props.accessibilityState.checked;
  return { press, progress, checked };
}

test('Guest shares the sheet, keeps mixed units and an optional goal on Back, and finishes without signup, storage or celebration', async () => {
  deviceDraft = 'unrelated registered draft';
  const originalFetch = globalThis.fetch;
  let requests = 0;
  globalThis.fetch = () => {
    requests++;
    throw Error('unexpected request');
  };
  try {
    for (const mode of ['light', 'dark']) {
      reducedMotion = mode === 'dark';
      if (reducedMotion) viewport = { width: 320, height: 568, fontScale: 1.3 };
      const tree = await render(Guest, { mode });
      const { press, progress, checked } = setupActions(tree);
      const sheet = tree.root.findByType(BottomSheet);
      const primary = button(tree, 'Continue');
      assert.equal(progress(), 50);
      assert.ok(checked('Metric'));
      assert.equal(
        text(tree)
          .split('\n')
          .filter((label) => label === 'TNYX').length,
        1,
      );
      assert.equal(sheet.props.aboveSheet, null);
      assert.ok(button(tree, 'Skip Setup'));
      assert.match(text(tree), /Choose your units/);
      assert.doesNotMatch(
        text(tree),
        /Alex|@|yrs|Male|170 cm|75 kg|Email|Password|Exit preview/,
      );
      assert.equal(sheet.findAllByType('TextInput').length, 0);
      await press('Imperial');
      await press('Weight, kilograms');
      assert.ok(checked('Custom'));
      await press('Continue');
      assert.equal(progress(), 100);
      assert.ok(button(tree, 'Go to Home') === primary);
      assert.ok(tree.root.findByType(BottomSheet) === sheet);
      assert.match(text(tree), /What's your goal/);
      assert.match(text(tree), /Optional\./);
      assert.doesNotMatch(
        text(tree),
        /Alex|@|170 cm|75 kg|Active|5 ft|165.3 lb/,
      );
      assert.ok(button(tree, 'Skip Setup'));
      assert.equal(primary.props.disabled, false);
      assert.equal(
        sheet
          .findAllByProps({ accessibilityRole: 'radio' })
          .filter((n) => n.props.accessibilityState.checked).length,
        0,
      );
      if (mode === 'dark') await press('Gain Weight, Gradually gain weight.');
      await act(async () => assert.equal(hardwareBack(), true));
      assert.equal(progress(), 50);
      assert.ok(checked('Custom'));
      assert.ok(checked('Weight, kilograms'));
      assert.ok(checked('Height, feet and inches'));
      assert.ok(checked('Distance, miles'));
      await press('Continue');
      assert.equal(
        checked('Gain Weight, Gradually gain weight.'),
        mode === 'dark',
      );
      await press('Go to Home');
      assert.deepEqual(navigation.splice(0), [['replace', '/home']]);
      assert.doesNotMatch(text(tree), /Congratulations!|Setup checks/);
      assert.equal(
        tree.root.findAllByProps({ accessibilityLabel: 'Setup checks' }).length,
        0,
      );
      assert.equal(draftReads, 0);
      assert.deepEqual(draftOperations, []);
      assert.equal(deviceDraft, 'unrelated registered draft');
      assert.equal(writes, 0);
    }
    assert.equal(requests, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('Skip Setup at either Guest step reaches Home only once and Back on the first step exits to its origin', async () => {
  for (const fromGoal of [false, true]) {
    const tree = await render(Guest);
    if (fromGoal) await setupActions(tree).press('Continue');
    const skip = button(tree, 'Skip Setup');
    const primary = button(tree, fromGoal ? 'Go to Home' : 'Continue');
    await act(async () => {
      skip.props.onPress();
      skip.props.onPress();
      primary.props.onPress();
    });
    assert.deepEqual(navigation.splice(0), [['replace', '/home']]);
    assert.equal(
      tree.root.findAllByProps({ accessibilityLabel: 'Setup checks' }).length,
      0,
    );
  }
  canGoBack = true;
  const back = await render(Guest);
  await setupActions(back).press('Back');
  assert.deepEqual(navigation.splice(0), [['back']]);
  canGoBack = false;
  await render(Guest);
  await act(async () => assert.equal(hardwareBack(), true));
  assert.deepEqual(navigation.splice(0), [['replace', '/welcome']]);
  assert.equal(draftReads, 0);
  assert.equal(writes, 0);
});

test('Guest launch ignores Device opt-in and all Guest routes stay development-only', async () => {
  const { press } = await previewTree();
  await press('Device');
  await press('Guest');
  assert.deepEqual(navigation.splice(0), [['push', '/guest']]);
  assert.deepEqual(draftOperations, []);
  const {
    appConfig,
  } = require('../../src/features/onboarding/preview/appConfig.ts');
  const before = appConfig.startAt;
  try {
    appConfig.startAt = 'guest';
    const index = require('../../src/app/index.tsx').default;
    const tree = await render(index);
    assert.match(text(tree), /Choose your units/);
    assert.ok(button(tree, 'Skip Setup'));
    globalThis.__DEV__ = false;
    for (const Page of [Guest, index]) {
      let root;
      await act(async () => {
        root = create(React.createElement(Page));
      });
      trees.push(root);
      assert.equal(root.toJSON(), null);
    }
  } finally {
    appConfig.startAt = before;
  }
});

async function withSetup(kind, changes, run) {
  const previous = onboardingConfig[kind];
  try {
    onboardingConfig[kind] = { ...previous, ...changes };
    await run();
  } finally {
    onboardingConfig[kind] = previous;
  }
}

test('Registered completion follows the last visible question after reorder or removal, including its checkpoint and ring', async () => {
  await withSetup(
    'registered',
    { steps: ['goal', 'height', 'units'] },
    async () => {
      const { tree, press, progress } = await previewTree();
      assert.ok(button(tree, 'Start setup · 3 steps'));
      await press('Device');
      await press('Start setup · 3 steps');
      const sheet = tree.root.findByType(BottomSheet);
      const primary = button(tree, 'Continue');
      assert.equal(progress(), 33);
      assert.equal(primary.props.disabled, true);
      assert.ok(!button(tree, 'Skip Setup'));
      assert.doesNotMatch(text(tree), /170 cm|75 kg|Active|Alex/);
      await press('Lose Weight, Gradually lose weight.');
      await press('Continue');
      assert.equal(progress(), 67);
      assert.match(text(tree), /How tall are you/);
      await press('Continue');
      assert.equal(progress(), 100);
      assert.match(text(tree), /Choose your units/);
      await press('Imperial');
      await press('Continue');
      assert.ok(button(tree, 'Go to Home') === primary);
      assert.ok(tree.root.findByType(BottomSheet) === sheet);
      assert.equal(
        tree.root.findByProps({ accessibilityLabel: 'Setup checks' }).props
          .accessibilityValue.text,
        '3 of 3 steps checked',
      );
      assert.doesNotMatch(
        text(tree),
        /Lose Weight|5 ft 7 in|Activity|165.3 lb/,
      );
      assert.equal(JSON.parse(deviceDraft).furthest, 'units');
      await press('Exit preview');
      await press('Resume · Units');
      assert.equal(progress(), 100);
      await press('Continue');
      await press('Back');
      assert.match(text(tree), /Choose your units/);
      await press('Continue');
      await press('Go to Home');
      assert.equal(deviceDraft, null);
      assert.deepEqual(navigation.splice(0), [['push', '/home']]);
    },
  );
  await withSetup('registered', { steps: ['height'] }, async () => {
    const { tree, press, progress } = await previewTree();
    await press('Setup progress');
    assert.match(text(tree), /Congratulations!/);
    const single = tree.root.findByProps({
      accessibilityLabel: 'Setup checks',
    });
    assert.equal(single.props.accessibilityValue.text, '1 of 1 step checked');
    assert.equal(
      single
        .findAllByType('View')
        .filter((node) => style(node.props.style).borderWidth > 0).length,
      1,
    );
    assert.doesNotMatch(text(tree), /Maintain|Active|75 kg|Goal|Weight/);
    await press('Back');
    assert.equal(progress(), 100);
    await press('Continue');
    await press('Go to Home');
    assert.deepEqual(navigation, [['push', '/home']]);
  });
});

test('Registered direct finish without Goal or celebration preserves the cleanup gate', async () => {
  await withSetup(
    'registered',
    { steps: ['units', 'activityLevel'], showCelebration: false },
    async () => {
      const { tree, press, progress } = await previewTree();
      assert.ok(!button(tree, 'Setup progress'));
      await press('Device');
      await press('Start setup · 2 steps');
      const primary = button(tree, 'Continue');
      await press('Continue');
      assert.equal(progress(), 100);
      assert.ok(button(tree, 'Go to Home') === primary);
      assert.equal(primary.props.disabled, true);
      assert.ok(!button(tree, 'Skip Setup'));
      const radio = tree.root.findAllByProps({ accessibilityRole: 'radio' })[0];
      await press(radio.props.accessibilityLabel);
      assert.match(text(tree), /Opening Home clears/);
      beforeDraftDelete = async () => {
        throw Error('storage busy');
      };
      await press('Go to Home');
      assert.ok(button(tree, 'Retry') === primary);
      assert.deepEqual(navigation, []);
      beforeDraftDelete = undefined;
      await press('Retry');
      assert.deepEqual(navigation, [['push', '/home']]);
      assert.equal(deviceDraft, null);
    },
  );
});

test('A longer Guest flow uses only its own ordered list with optional Goal and dynamic units', async () => {
  await withSetup(
    'guest',
    { steps: ['units', 'height', 'goal', 'currentWeight'] },
    async () => {
      const tree = await render(Guest);
      const { press, progress } = setupActions(tree);
      const primary = button(tree, 'Continue');
      assert.equal(progress(), 25);
      await press('Imperial');
      await press('Continue');
      assert.equal(progress(), 50);
      assertWheel(tree, ['5′', '7″', 'ft/in']);
      assert.match(text(tree), /How tall are you/);
      assert.ok(button(tree, 'Skip Setup'));
      await press('Continue');
      assert.equal(progress(), 75);
      assert.match(text(tree), /What's your goal/);
      await press('Continue');
      assert.equal(progress(), 100);
      assertWheel(tree, ['165', '3', 'lb']);
      assert.match(text(tree), /What's your weight/);
      assert.ok(button(tree, 'Go to Home') === primary);
      assert.equal(buildFlow('registered').steps.length, 10);
      await press('Go to Home');
      assert.deepEqual(navigation, [['replace', '/home']]);
      assert.deepEqual(draftOperations, []);
    },
  );
});

test('Empty Guest and Registered lists lead to Home without a summary, invalid cursor or division by zero', async () => {
  await withSetup('guest', { steps: [] }, async () => {
    const tree = await render(Guest);
    assert.equal(tree.root.findByType('Redirect').props.href, '/home');
    assert.equal(tree.root.findAllByType(BottomSheet).length, 0);
  });
  await withSetup('registered', { steps: [] }, async () => {
    const { tree, press } = await previewTree();
    assert.ok(!button(tree, 'Setup progress'));
    assert.ok(!button(tree, 'Device'));
    await press('Go to Home');
    assert.deepEqual(navigation.splice(0), [['push', '/home']]);
    const signup = await render(Email);
    const next = setupActions(signup).press;
    for (const input of ['demo@example.com', '123456', 'samplepass']) {
      await act(async () =>
        signup.root.findByType('TextInput').props.onChangeText(input),
      );
      await next('Continue');
    }
    assert.deepEqual(navigation, [['replace', '/home']]);
    assert.equal(
      signup.root.findAllByProps({ accessibilityRole: 'progressbar' }).length,
      0,
    );
    assert.deepEqual(draftOperations, []);
  });
});

test('Guest progress, skip, profile and celebration switches are independent of navigation', async () => {
  await withSetup(
    'guest',
    {
      steps: ['goal'],
      showProgress: false,
      allowSkip: false,
      showCelebration: true,
    },
    async () => {
      const tree = await render(Guest);
      const { press } = setupActions(tree);
      assert.ok(!button(tree, 'Skip Setup'));
      assert.equal(
        tree.root.findAllByProps({ accessibilityRole: 'progressbar' }).length,
        0,
      );
      assert.match(text(tree), /TNYX/);
      await press('Continue');
      assert.match(text(tree), /Congratulations!/);
      assert.equal(
        tree.root.findByProps({ accessibilityLabel: 'Setup checks' }).props
          .accessibilityValue.now,
        1,
      );
      assert.doesNotMatch(text(tree), /Maintain|165.3 lb|75 kg|170 cm|Active/);
      await press('Go to Home');
      assert.deepEqual(navigation, [['replace', '/home']]);
    },
  );
});

test('Android OTP keeps its keyboard action while iOS uses the bare number pad', () => {
  const { otpStep } = require('../../src/features/onboarding/steps/OtpStep.ts');
  try {
    for (const [os, action] of [
      ['android', 'next'],
      ['ios', 'default'],
    ]) {
      mockPlatform.OS = os;
      const { field } = otpStep('test@example.com', '123456');
      assert.equal(field.returnKeyType, action);
      assert.equal(field.keyboardType, 'number-pad');
      assert.equal(field.codeLength, 6);
    }
  } finally {
    mockPlatform.OS = 'ios';
  }
});

test('Short layouts keep a single brand, accessible username rules and a complete identity row only when it fits', async () => {
  viewport = { width: 320, height: 568, fontScale: 1.3 };
  const tree = await render(Email);
  const press = () => act(async () => button(tree, 'Continue').props.onPress());
  const edit = (value) =>
    act(async () =>
      tree.root.findByType('TextInput').props.onChangeText(value),
    );
  for (const value of ['test@example.com', '012345']) {
    await edit(value);
    await press();
  }
  assert.match(text(tree), /Sample only · 8–64 characters/);
  await edit('samplepass');
  await press();
  assert.match(
    tree.root.findByType('TextInput').props.accessibilityHint,
    /Start with a letter/,
  );
  await edit('sam29');
  const profile = tree.root.findAllByType('ScrollView')[0];
  const layout = (height) =>
    act(async () =>
      profile.props.onLayout({ nativeEvent: { layout: { height } } }),
    );
  await layout(20);
  assert.equal(labelsIn(profile), '');
  await layout(120);
  assert.match(labelsIn(profile), /@sam29/);
  assert.equal(
    text(tree)
      .split('\n')
      .filter((label) => label === 'TNYX').length,
    1,
  );
  assert.equal(button(tree, 'Continue').props.disabled, false);
});

test('Sex tiles become a single selectable list on narrow screens or when text is enlarged', async () => {
  for (const device of [
    { width: 320, height: 568, fontScale: 1 },
    { ...phone, fontScale: 1.5 },
  ]) {
    viewport = device;
    const { sheet, press } = await openSexStep('dark');
    const group = sheet.findByProps({ accessibilityRole: 'radiogroup' });
    assert.equal(group.props.style.flexDirection, 'column');
    const options = group.findAllByProps({ accessibilityRole: 'radio' });
    assert.equal(options.length, 3);
    assert.ok(
      options.every(
        (option) =>
          option.findByType('AnimatedView').props.style.minHeight === 60,
      ),
    );
    await press('Other');
    assert.deepEqual(
      options.map((option) => option.props.accessibilityState.checked),
      [false, false, true],
    );
  }
});

test('A measurement only joins the profile after Continue and leaves it on Back', async () => {
  const { tree, sheet, press } = await openUnitsStep('light', 'Female');
  const profile = () => sheet.findAllByType('ScrollView')[0];
  const badge = (label) =>
    profile().findAllByProps({ accessibilityLabel: label });
  const primary = button(tree, 'Continue');
  await press('Continue');
  assert.equal(badge('170 cm').length, 0);
  assert.equal(badge('75 kg').length, 0);
  assertWheel(tree, ['170', '0', 'cm']);
  await press('Continue');
  assert.equal(badge('170 cm').length, 1);
  assert.equal(badge('75 kg').length, 0);
  await press('Continue');
  for (const label of ['170 cm', '75 kg', 'Female']) {
    const [view] = badge(label);
    assert.equal(view.props.style.minHeight, 40);
    assert.equal(style(view.findByType('Text').props.style).fontSize, 15);
  }
  await press('Back');
  assert.equal(badge('75 kg').length, 0);
  assert.ok(primary === button(tree, 'Continue'));
  await press('Back');
  assert.equal(badge('170 cm').length, 0);
  assertWheel(tree, ['170', '0', 'cm']);
});
