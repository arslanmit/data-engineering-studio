// The browser plays fixed teaching scenarios. Existing technical diagrams link to the source and measured evidence.
const frame = (title, detail, values, active, step, options = {}) =>
  ({title, detail, values, active, step, stop: false, ...options});

function timeline(labels, frames) {
  return frames.map(({values, ...state}) => ({
    ...state,
    lanes: labels.map((label, index) => [label, values[index]])
  }));
}

function kafka(frames) {
  return timeline(['Producer', 'Partition 0', 'Partition 1', 'Partition 2', 'Consumer group'], frames)
    .map(state => ({
      ...state,
      ownership: state.lanes.slice(1, 4).map(([, value]) => {
        if (value.startsWith('Unassigned')) return 'Unassigned';
        return 'Consumer ' + value[0];
      })
    }));
}
const spark = (frames) => timeline(
  ['Kafka source', 'Micro-batch', 'Parquet sink', 'Checkpoint'],
  frames
);
const terraform = (frames) => timeline(
  ['Module input', 'Validation', 'Saved plan', 'Local state'],
  frames
);
function ci(frames) {
  return timeline(['Trigger', 'Python and Chromium', 'Scala', 'Airflow, Terraform, Delta, dbt and release gate', 'Pages'], frames)
    .map(state => {
      const combined = state.lanes[3][1].replace(/^All /, '');
      const status = combined[0].toUpperCase() + combined.slice(1);
      return {
        ...state,
        jobs: [...state.lanes.slice(1, 3), ['Airflow', status], ['Terraform', status], ['Spark / Delta', status], ['dbt warehouse', status], ['Release gate', status]]
      };
    });
}
const scala = (frames) => timeline(
  ['JSONL input', 'Parser', 'Typed contract', 'Decision'],
  frames
);

const routeEvent = frame(
  'Route evt-042 to partition 0',
  'The teaching producer routes by numeric ID modulo 3. Partition 0 now has offset 42, while its committed next offset remains 42.',
  ['evt-042', 'A · offset 42 appended', 'A · idle', 'A · idle', '1 member · lag 1'],
  [0, 1], 2
);
const groupReady = frame(
  'Consumer A owns three partitions',
  'The group has one active member. Each partition has exactly one owner within this group.',
  ['evt-042 queued', 'A owns', 'A owns', 'A owns', '1 member · stable'],
  [1, 2, 3, 4], 0
);
const groupComplete = frame(
  'Verify all partitions and the handoff',
  'Consumer B leaves and A owns all partitions again. The next offset is 43 on partition 0. The event is available to independent consumer groups, including the Spark example.',
  ['evt-042 available', 'A · next offset 43', 'A owns', 'A owns', '1 member · lag 0'],
  [1, 2, 3, 4], 4
);

const batchStarts = frame(
  'Read a bounded offset range',
  'The completed checkpoint identifies offset 42 as the next source offset on partition 0. This teaching batch covers offsets [42, 43) and contains evt-042.',
  ['evt-042 · offset 42', 'Batch 7 · running', '0 rows for evt-042', 'Next offset 42'],
  [0, 1], 0
);
const batchComplete = frame(
  'Advance the completed checkpoint',
  'Spark records batch completion. A later run with the same checkpoint resumes from offset 43 in this partition.',
  ['Next offset 43', 'Batch 7 · committed', '1 row for evt-042', 'Next offset 43'],
  [3], 2
);
const batchVerified = frame(
  'Reconcile the output by event ID',
  'Check the expected event IDs against the sink. The example finds one evt-042 row, zero missing IDs and zero duplicate IDs.',
  ['evt-042 expected', 'Batch 7 · reconciled', '1 row for evt-042', 'Next offset 43'],
  [2, 3], 3
);

const tfInput = frame(
  'Pass inputs to the traffic module',
  'The root module passes two workers and balanced routing to the child module. The child module stores the settings in a local terraform_data resource.',
  ['2 workers · balanced', 'Waiting', '—', 'Empty'],
  [0], 0
);
const tfValidate = frame(
  'Validate the profile',
  'The worker count is a whole number from one to four, and balanced is an allowed routing value.',
  ['2 workers · balanced', 'Passed', '—', 'Empty'],
  [1], 1
);
const tfCleanup = frame(
  'Remove the exercise resource',
  'Destroy the local teaching resource and verify that the state list is empty.',
  ['2 workers · balanced', 'Passed', 'Destroy applied', 'Empty'],
  [2, 3], 4
);

const ciTrigger = frame(
  'Start checks for a push to main',
  'The workflow checks one revision. The release depends on every required verification job.',
  ['Push to main', 'Queued', 'Queued', 'Queued', 'Waiting on checks'],
  [0], 0
);
const ciRunning = frame(
  'Run the seven required jobs in parallel',
  'Python and Chromium, Scala, Airflow, Terraform, Delta, the dbt warehouse and the release gate each report a result. The last five jobs share a diagram lane.',
  ['Push to main', 'Running', 'Running', 'All running', 'Waiting on checks'],
  [1, 2, 3], 1
);
const ciBuild = frame(
  'Build the Pages artifact',
  'All seven checks passed for this main revision. The Pages workflow builds the static files and writes the commit SHA to revision.txt.',
  ['Push to main', 'Passed', 'Passed', 'All passed', 'Artifact ready'],
  [4], 3
);
const ciPublish = frame(
  'Publish and verify the revision',
  'After publishing, compare the live revision.txt value to the expected commit SHA.',
  ['Push to main', 'Passed', 'Passed', 'All passed', 'SHA matched'],
  [4], 4
);

const readScala = frame(
  'Read the evt-042 input line',
  'An example JSONL line includes schema version 1, event type level_started and the player’s level. The reader carries the source line number into validation.',
  ['evt-042 · JSONL', 'Waiting', 'Waiting', 'Waiting'],
  [0], 0, {line: 3}
);
const parseScala = frame(
  'Parse a JSON object',
  'The JSON parser forwards the object to contract validation. An invalid field can still fail the contract even when the JSON parses.',
  ['evt-042 · JSONL', 'Object parsed', 'Waiting', 'Waiting'],
  [1], 1, {line: 4}
);
const validateScala = frame(
  'Construct a typed Event',
  'With a valid event ID, supported event type and integer level 7, the validator returns a Right containing the typed event.',
  ['evt-042 · JSONL', 'Object parsed', 'Right(Event)', 'Waiting'],
  [2], 2, {line: 8}
);
const acceptScala = frame(
  'Emit the accepted decision',
  'The output keeps the normalized event fields and labels the source line accepted. The Kafka example follows the same synthetic event ID.',
  ['evt-042 · JSONL', 'Object parsed', 'Right(Event)', 'Accepted · evt-042'],
  [3], 3, {line: 3}
);

export const scenarios = {
  kafka: {
    title: 'Partition routing and rebalance',
    fault: 'Consumer leaves before commit',
    question: 'Which position can another consumer resume from if the first consumer finishes a write before committing its offset?',
    normal: kafka([
      groupReady,
      routeEvent,
      frame('Consumer B joins', 'Once the group stabilizes, A owns partition 0 and B owns partitions 1 and 2. The partition IDs here illustrate one possible assignment.',
        ['evt-042 available', 'A owns', 'B owns', 'B owns', '2 members · stable'], [2, 3, 4], 1),
      frame('Commit the next offset', 'After processing evt-042, A commits next offset 43. Lag on partition 0 reaches zero.',
        ['evt-042 available', 'A · next offset 43', 'B owns', 'B owns', '2 members · lag 0'], [1, 4], 3),
      groupComplete
    ]),
    incident: kafka([
      groupReady,
      routeEvent,
      frame('A disconnects before committing', 'The sink write completed, but next offset 43 has not been committed. The coordinator revokes A’s assignment and waits for a member.',
        ['evt-042 available', 'Unassigned · next offset 42', 'Unassigned', 'Unassigned', '0 members · lag 1'],
        [1, 4], 3, {stop: true}),
      frame('B replays from the committed position', 'B joins and starts from committed offset 42. The existing business key evt-042 makes the repeated sink write a no-op.',
        ['evt-042 replayed', 'B · replaying offset 42', 'B owns', 'B owns', '1 member · lag 1'], [1, 2, 3, 4], 1),
      frame('Commit and verify the sink', 'B commits next offset 43 after checking the write. The group lag is zero and the sink has exactly one row for evt-042.',
        ['evt-042 available', 'B · next offset 43', 'B owns', 'B owns', '1 member · lag 0'], [1, 4], 4)
    ])
  },
  spark: {
    title: 'Micro-batch progress and checkpoint recovery',
    fault: 'Driver stops during a batch',
    question: 'What must the restarted query reuse, and which batch can it process again?',
    normal: spark([
      batchStarts,
      frame('Publish the Parquet batch', 'The sink publishes batch 7. The query still has to record successful completion of that batch.',
        ['evt-042 · offset 42', 'Batch 7 · writing complete', '1 row for evt-042', 'Next offset 42'], [2], 1),
      batchComplete,
      batchVerified
    ]),
    incident: spark([
      batchStarts,
      frame('The driver stops before the sink commit', 'The persisted query progress still points to the unfinished batch. The example stops before publishing output for batch 7.',
        ['evt-042 · offset 42', 'Batch 7 · interrupted', '0 rows for evt-042', 'Next offset 42'], [1], 1, {stop: true}),
      frame('Restart with the original checkpoint', 'With the original checkpoint and sink paths, the restarted query reprocesses the unfinished range. This example keeps the input available for replay.',
        ['evt-042 · offset 42', 'Batch 7 · retried', '1 row for evt-042', 'Next offset 42'], [1, 2, 3], 2),
      batchComplete,
      batchVerified
    ])
  },
  terraform: {
    title: 'Validate, plan, apply and destroy',
    fault: 'Worker count exceeds the module limit',
    question: 'Where does validation stop this plan, and what should already exist in state at that point?',
    normal: terraform([
      tfInput,
      tfValidate,
      frame('Inspect the saved plan', 'An empty local state makes this a create plan for one terraform_data resource. Review the proposed action before applying.',
        ['2 workers · balanced', 'Passed', 'Create 1', 'Empty'], [2], 2),
      frame('Apply the reviewed plan', 'Apply the saved plan and inspect the resulting local state. The module output can configure the Traffic Storm exercise.',
        ['2 workers · balanced', 'Passed', 'Applied', '1 local resource'], [3], 3),
      tfCleanup
    ]),
    incident: terraform([
      frame('A profile requests five workers', 'The root module forwards the requested profile to the child module.',
        ['5 workers · balanced', 'Waiting', '—', 'Empty'], [0], 0),
      frame('Variable validation fails', 'Five exceeds the supported range. Planning stops before a valid plan is saved.',
        ['5 workers · balanced', 'Rejected', 'Unavailable', 'Empty'], [1], 1, {stop: true}),
      frame('Correct and revalidate the profile', 'Reduce the worker count to two and run validation again. The corrected profile passes.',
        ['2 workers · balanced', 'Passed', '—', 'Empty'], [0, 1], 1),
      frame('Save a fresh plan and review it', 'Plan against the same empty local state with the corrected inputs. One local resource will be created.',
        ['2 workers · balanced', 'Passed', 'Create 1', 'Empty'], [2], 2),
      frame('Apply the reviewed plan', 'Apply the saved plan after reviewing the proposed resource. State now tracks the local teaching resource.',
        ['2 workers · balanced', 'Passed', 'Applied', '1 local resource'], [3], 3),
      tfCleanup
    ])
  },
  ci: {
    title: 'Parallel checks and release gates',
    fault: 'Scala check fails',
    question: 'Should Pages build when Scala fails and all other checks pass?',
    normal: ci([ciTrigger, ciRunning, ciBuild, ciPublish]),
    incident: ci([
      ciTrigger,
      ciRunning,
      frame('The release gate blocks the revision', 'The Scala contract check fails. Its result prevents the dependent release job from starting even though the other jobs passed.',
        ['Push to main', 'Passed', 'Failed', 'All passed', 'Skipped'], [2, 4], 2, {stop: true}),
      frame('Verify a new revision', 'Correct the expected Scala behavior and push a new revision. The workflow checks it again before evaluating the release gate.',
        ['New push to main', 'Rechecking', 'Rechecking', 'All rechecking', 'Waiting on checks'], [0, 1, 2, 3], 1),
      ciBuild,
      ciPublish
    ])
  },
  scala: {
    title: 'JSONL to typed event',
    fault: 'The producer sends a fractional level',
    question: 'Which line produces the rejection, and what should the decision contain so the event can be corrected?',
    normal: scala([readScala, parseScala, validateScala, acceptScala]),
    incident: scala([
      readScala,
      parseScala,
      frame('The integer check returns InvalidLevel', 'Level 7.5 parses as JSON but fails the integer range check. The validator returns a Left describing the rejection.',
        ['evt-042 · level 7.5', 'Object parsed', 'Left(InvalidLevel)', 'Waiting'], [2], 2, {stop: true, line: 7}),
      frame('Record the quarantine decision', 'The rejected decision keeps the original text and the invalid_level reason so the source can be corrected.',
        ['evt-042 · level 7.5', 'Object parsed', 'Left(InvalidLevel)', 'Quarantined · invalid_level'], [3], 3, {line: 9}),
      frame('Read the corrected input', 'The producer resubmits evt-042 with integer level 7. The original quarantine entry remains an audit record.',
        ['evt-042 · level 7', 'Waiting', 'Waiting', 'Waiting'], [0], 0, {line: 3}),
      parseScala,
      validateScala,
      acceptScala
    ])
  }
};
