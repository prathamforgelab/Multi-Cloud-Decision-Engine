import type * as jestDomMatchers from "@testing-library/jest-dom/matchers";

declare module "vitest" {
  interface Matchers<R = void | Promise<void>, T = unknown>
    extends jestDomMatchers.TestingLibraryMatchers<T, R> {}
}
