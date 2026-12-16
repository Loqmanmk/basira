import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { App } from "../src/App";

test("says that assistance is not available yet", () => {
  render(<App />);

  expect(screen.getByRole("heading", { level: 1, name: "Basira" })).toBeInTheDocument();
  expect(screen.getByText(/pas encore disponible/)).toBeInTheDocument();
});

test("says that it does not replace a white cane", () => {
  render(<App />);

  expect(screen.getByText(/ne remplace pas une canne blanche/)).toBeInTheDocument();
});
