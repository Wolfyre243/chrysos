import { configureStore, createListenerMiddleware } from "@reduxjs/toolkit";

import { apiSlice } from "./api-slice";

export function makeStore() {
  // Each store gets its own listener middleware, so listeners added to one store never run for
  // another. Add listeners with `dispatch(addAppListener(...))` from `./listener-middleware`.
  const listenerMiddleware = createListenerMiddleware();
  return configureStore({
    reducer: {
      [apiSlice.reducerPath]: apiSlice.reducer,
    },
    middleware: (getDefaultMiddleware) =>
      getDefaultMiddleware()
        .prepend(listenerMiddleware.middleware)
        .concat(apiSlice.middleware),
  });
}

export type AppStore = ReturnType<typeof makeStore>;
export type RootState = ReturnType<AppStore["getState"]>;
export type AppDispatch = AppStore["dispatch"];
