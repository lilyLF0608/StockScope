export function isLatestRequest(requestId: number, latestRequestId: number, aborted: boolean): boolean {
  return !aborted && requestId === latestRequestId
}
