export const sexChoices = [
  { label: 'Male', icon: 'male' },
  { label: 'Female', icon: 'female' },
  { label: 'Other', icon: 'more_horiz' },
] as const;

export type SexChoice = (typeof sexChoices)[number]['label'];

export const activityChoices = [
  {
    label: 'Sedentary',
    icon: 'computer',
    steps: '<3K steps',
    spoken: 'under 3,000 steps',
    description: 'I sit most of the day.',
  },
  {
    label: 'Light',
    icon: 'directions_car',
    steps: '3–7K steps',
    spoken: '3,000 to 7,000 steps',
    description: 'I take short walks.',
  },
  {
    label: 'Active',
    icon: 'directions_walk',
    steps: '7–10K steps',
    spoken: '7,000 to 10,000 steps',
    description: 'I move and exercise regularly.',
  },
  {
    label: 'Very Active',
    icon: 'directions_run',
    steps: '10K+ steps',
    spoken: '10,000 steps or more',
    description: 'I do intense physical activity.',
  },
  {
    label: 'Dynamic',
    icon: 'directions_bike',
    steps: '5–20K steps',
    spoken: '5,000 to 20,000 steps',
    description: 'My activity varies day to day.',
  },
] as const;

export type ActivityLevel = (typeof activityChoices)[number]['label'];

export const goals = [
  {
    label: 'Lose Weight',
    icon: 'trending_down',
    description: 'Gradually lose weight.',
  },
  {
    label: 'Maintain',
    icon: 'trending_flat',
    description: 'Keep my weight steady.',
  },
  {
    label: 'Gain Weight',
    icon: 'trending_up',
    description: 'Gradually gain weight.',
  },
] as const;

export type Goal = (typeof goals)[number]['label'];
