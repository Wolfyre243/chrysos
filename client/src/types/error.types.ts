/** The body of every error response, matching `ErrorBody` on the server. */
export interface ErrorBody<TDetails = Record<string, unknown>> {
  code: string;
  message: string;
  details: TDetails;
}
