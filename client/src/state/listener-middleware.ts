import { addListener, type TypedStartListening } from "@reduxjs/toolkit";

import type { AppDispatch, RootState } from "./store";

/**
 * Adds a listener to the store it is dispatched to: `dispatch(addAppListener({ actionCreator,
 * effect }))`, typed for this app. Each store makes its own listener middleware in `makeStore()`,
 * so a listener never reaches another store (or another test's store).
 */
export const addAppListener = addListener.withTypes<RootState, AppDispatch>();
export type AppAddListener = typeof addAppListener;

/** A store's `startListening`, typed for this app, for listeners `makeStore()` registers. */
export type AppStartListening = TypedStartListening<RootState, AppDispatch>;
