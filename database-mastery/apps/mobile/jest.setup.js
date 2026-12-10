// Native animation runtimes do not exist under Jest. The official Reanimated mock imports the real runtime in this
// version, so a minimal stand-in covering the API this app uses is provided instead (animations resolve instantly).
jest.mock('react-native-worklets', () => ({}));
jest.mock('react-native-reanimated', () => {
  const RN = require('react-native');
  const builder = () => {
    const b = new Proxy(function () {}, { get: () => () => b, apply: () => b });
    return b;
  };
  const strip = (C) => {
    const W = ({ entering, exiting, layout, animatedProps, ...p }) => require('react').createElement(C, p);
    return W;
  };
  const Animated = { View: strip(RN.View), Text: strip(RN.Text), ScrollView: strip(RN.ScrollView), createAnimatedComponent: strip };
  const value = (v) => v;
  return {
    __esModule: true,
    default: Animated,
    ...Animated,
    useSharedValue: (v) => ({ value: v }),
    useAnimatedStyle: () => ({}),
    useAnimatedProps: () => ({}),
    useReducedMotion: () => true,
    cancelAnimation: () => {},
    withTiming: value,
    withSpring: value,
    withDelay: (_d, v) => v,
    withRepeat: value,
    withSequence: (...v) => v[v.length - 1],
    Easing: new Proxy({}, { get: () => () => () => 0 }),
    FadeIn: builder(), FadeOut: builder(), FadeInDown: builder(), FadeInUp: builder(), FadeInLeft: builder(),
    FadeInRight: builder(), FadeOutLeft: builder(), ZoomIn: builder(),
  };
});
