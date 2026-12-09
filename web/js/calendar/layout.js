// Side-by-side layout of overlapping events in the week view. Pure, no DOM.

/**
 * Give each event a `lane` and a `lanes` count so overlapping events can be drawn
 * next to each other. Events must be sorted by start. Returns the same events.
 */
export function assignLanes(events) {
  let cluster = [];
  let clusterEnd = -1;
  let laneEnds = [];

  const closeCluster = () => {
    for (const ev of cluster) ev.lanes = laneEnds.length;
    cluster = [];
    laneEnds = [];
  };

  for (const ev of events) {
    const end = ev.start + ev.dur;
    if (cluster.length && ev.start >= clusterEnd) closeCluster();
    let lane = laneEnds.findIndex((laneEnd) => laneEnd <= ev.start);
    if (lane < 0) {
      lane = laneEnds.length;
      laneEnds.push(end);
    } else {
      laneEnds[lane] = end;
    }
    ev.lane = lane;
    cluster.push(ev);
    clusterEnd = cluster.length === 1 ? end : Math.max(clusterEnd, end);
  }
  closeCluster();
  return events;
}
