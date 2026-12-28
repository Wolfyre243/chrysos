import { createAction } from "@reduxjs/toolkit";
import { describe, expect, it, vi } from "vitest";

import { addAppListener } from "./listener-middleware";
import { makeStore } from "./store";

const ping = createAction("test/ping");

describe("makeStore", () => {
  it("runs a listener for actions on its own store", () => {
    const store = makeStore();
    const effect = vi.fn();
    store.dispatch(addAppListener({ actionCreator: ping, effect }));

    store.dispatch(ping());

    expect(effect).toHaveBeenCalledOnce();
  });

  it("gives each store its own listeners", () => {
    const first = makeStore();
    const second = makeStore();
    const effect = vi.fn();
    first.dispatch(addAppListener({ actionCreator: ping, effect }));

    second.dispatch(ping());

    expect(effect).not.toHaveBeenCalled();
  });
});
