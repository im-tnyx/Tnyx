import type { ImageSourcePropType } from 'react-native';

// Static requires let Metro select a local density variant on each platform.
export const iconRegistry = {
  alternate_email: {
    source: require('./assets/alternate_email.png'),
    mirrorInRTL: false,
  },
  arrow_back: {
    source: require('./assets/arrow_back.png'),
    mirrorInRTL: true,
  },
  arrow_forward: {
    source: require('./assets/arrow_forward.png'),
    mirrorInRTL: true,
  },
  calendar_today: {
    source: require('./assets/calendar_today.png'),
    mirrorInRTL: false,
  },
  check: {
    source: require('./assets/check.png'),
    mirrorInRTL: false,
  },
  computer: {
    source: require('./assets/computer.png'),
    mirrorInRTL: false,
  },
  directions_bike: {
    source: require('./assets/directions_bike.png'),
    mirrorInRTL: false,
  },
  directions_car: {
    source: require('./assets/directions_car.png'),
    mirrorInRTL: false,
  },
  directions_run: {
    source: require('./assets/directions_run.png'),
    mirrorInRTL: false,
  },
  directions_walk: {
    source: require('./assets/directions_walk.png'),
    mirrorInRTL: false,
  },
  female: {
    source: require('./assets/female.png'),
    mirrorInRTL: false,
  },
  male: {
    source: require('./assets/male.png'),
    mirrorInRTL: false,
  },
  monitor_weight: {
    source: require('./assets/monitor_weight.png'),
    mirrorInRTL: false,
  },
  more_horiz: {
    source: require('./assets/more_horiz.png'),
    mirrorInRTL: false,
  },
  person: {
    source: require('./assets/person.png'),
    mirrorInRTL: false,
  },
  square_foot: {
    source: require('./assets/square_foot.png'),
    mirrorInRTL: false,
  },
  straighten: {
    source: require('./assets/straighten.png'),
    mirrorInRTL: false,
  },
  trending_down: {
    source: require('./assets/trending_down.png'),
    mirrorInRTL: false,
  },
  trending_flat: {
    source: require('./assets/trending_flat.png'),
    mirrorInRTL: false,
  },
  trending_up: {
    source: require('./assets/trending_up.png'),
    mirrorInRTL: false,
  },
  visibility: {
    source: require('./assets/visibility.png'),
    mirrorInRTL: false,
  },
  visibility_off: {
    source: require('./assets/visibility_off.png'),
    mirrorInRTL: false,
  },
} satisfies Record<
  string,
  { source: ImageSourcePropType; mirrorInRTL: boolean }
>;

export type IconName = keyof typeof iconRegistry;
