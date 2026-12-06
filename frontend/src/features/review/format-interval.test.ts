import { formatInterval } from "./format-interval";

const MIN = 60;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;

describe("formatInterval", () => {
  it.each([
    [1 * MIN, "1 min"],
    [5.5 * MIN, "6 min"],
    [10 * MIN, "10 min"],
    [59 * MIN, "59 min"],
    [60 * MIN, "1 h"],
    [23 * HOUR, "23 h"],
    [1 * DAY, "1 d"],
    [30 * DAY, "30 d"],
    [31 * DAY, "1 m"],
    [330 * DAY, "11 m"],
    [360 * DAY, "1 a"],
    [540 * DAY, "1,5 a"],
    [3 * 365 * DAY, "3 a"],
  ])("%d s → %s", (seconds, expected) => {
    expect(formatInterval(seconds)).toBe(expected);
  });
});
