import { setupListeners } from "@reduxjs/toolkit/query";
import { useEffect, useState, type ReactNode } from "react";
import { Provider } from "react-redux";

import { makeStore } from "@/state/store";

/** Gives the app its Redux store, made once when the app mounts. */
export function StoreProvider({ children }: { children: ReactNode }) {
  const [store] = useState(makeStore);
  // Lets RTK Query refetch on window focus or reconnect. Effects run only in the browser.
  useEffect(() => setupListeners(store.dispatch), [store]);
  return <Provider store={store}>{children}</Provider>;
}
