const scalaSolution = [
  'import org.apache.spark.sql.DataFrame',
  'import org.apache.spark.sql.functions._',
  '',
  'def awards(events: DataFrame): DataFrame =',
  '  events.filter(col("points") > 0)',
  '    .groupBy("player")',
  '    .agg(sum("points").as("total"))',
  '    .orderBy("player")'
].join('\n');

const thresholds = [
  'environment = "staging"',
  'min_players = 2',
  'min_points = 25'
].join('\n');

const policy = JSON.stringify({
  trigger: 'push', branch: 'main', requireChecks: true, verifyDigest: true
}, null, 2);

const sqlSolution = [
  'SELECT player, SUM(points) AS total',
  'FROM events',
  'WHERE points > 0',
  'GROUP BY player',
  'ORDER BY player;'
].join('\n');

export const challenges = {
  Scala: {
    language: 'scala',
    prompt: 'Fix awards(events) in Spark Scala. Input events have distinct event IDs upstream, even when two rows have identical player and points values. Aggregate positive points by player. Keep every positive award and return player and total sorted by player.',
    starter: scalaSolution.replace('events.filter', 'events.distinct().filter').replace('> 0', '>= 0'),
    solution: scalaSolution,
    alternative: 'Use Spark SQL against a temporary view. Preserve equal awards from distinct events. Apply a stable event-ID rule upstream when retries are possible.'
  },
  Terraform: {
    language: 'hcl',
    prompt: 'Repair this terraform.tfvars for the staging reward manifest. Allow any artifact with at least two players and at least 25 points. Reject artifacts below either bound. The exercise accepts literal environment, min_players and min_points assignments.',
    starter: thresholds.replace('staging', 'development').replace('25', '24'),
    solution: thresholds,
    alternative: 'Use the same values in a reviewed environment-specific variable file. Keep the threshold checks in the module so CLI and CI callers use the same rules.'
  },
  'CI/CD': {
    language: 'json',
    prompt: 'Fix this release policy so only a push to main can promote an artifact. Require passing checks and match the candidate digest to the approved digest. Edit the four policy fields.',
    starter: policy.replace('push', 'pull_request').replaceAll('true', 'false'),
    solution: policy,
    alternative: 'Attach test evidence and an artifact digest to the build. Recheck the digest when promoting through a protected environment. Treat that promotion as separate from PR validation.'
  },
  SQL: {
    language: 'sql',
    prompt: 'Using events(player INTEGER, points INTEGER), return one row for each player with any positive awards. Output player and total columns sorted by player. Repeated positive amounts are separate awards. Ignore zero, negative and NULL points. The browser uses a visible example. Local grading adds private inputs.',
    starter: sqlSolution.replace('SUM(points)', 'SUM(DISTINCT points)').replace('> 0', '>= 0'),
    solution: sqlSolution,
    alternative: 'Use a filtered common table expression before aggregation. Explain why SUM(DISTINCT points) loses separate awards of equal value.'
  },
  Python: {
    language: 'python',
    prompt: 'Implement compact(deliveries). Input is a one-pass iterator of (event_id, points) pairs. Keep one pair per event ID using its first arrival, including zero-point events. Return a list in first-arrival order. Equal point amounts with different event IDs both remain.',
    starter: [
      'def compact(deliveries):',
      '    return sorted(set(deliveries))'
    ].join('\n'),
    solution: [
      'def compact(deliveries):',
      '    seen = set()',
      '    result = []',
      '    for event_id, points in deliveries:',
      '        if event_id not in seen:',
      '            seen.add(event_id)',
      '            result.append((event_id, points))',
      '    return result'
    ].join('\n'),
    alternative: 'Use an insertion-ordered dictionary and setdefault. For unbounded streams, plan how to store event IDs and define what happens when the retention window closes.'
  }
};

const routes = {
  Scala: ['grade', 'scala', 'Private checks · Spark Scala'],
  Terraform: ['delivery', 'thresholds', 'Private checks · Terraform variables'],
  'CI/CD': ['delivery', 'gate', 'Private checks · release policy'],
  SQL: ['grade', 'sql', 'Private checks · DuckDB'],
  Python: ['interview', 'python', 'Private checks · isolated Python']
};

const fixture = 'CREATE TABLE events(player INT, points INT); ' +
  'INSERT INTO events VALUES (7,8),(7,8),(7,-2),(5,9),(3,0),(2,NULL);';

async function assessPublicSql(code) {
  const kind = 'Public sample · DuckDB WASM';
  try {
    const {execute} = await import('./duck-engine.js');
    const {columns, rows, elapsedMs} = await execute(fixture, code);
    const passed = columns.join(',') === 'player,total' && JSON.stringify(rows) === '[[5,9],[7,16]]';
    const report = [columns.join(' | '), ...rows.slice(0, 12).map(row => row.join(' | '))];
    const verdict = passed ? 'The visible sample passed.' : 'Expected player 5 → 9 and player 7 → 16, in that order.';
    return {passed, kind, output: [verdict, elapsedMs.toFixed(1) + ' ms', ...report].join('\n')};
  } catch (error) {
    const unavailable = /failed to load|failed to fetch|import|wasm|instantiate/i.test(error.message);
    return {passed: unavailable ? null : false, kind, output: error.message};
  }
}

export async function assess(topic, code, local) {
  if (!Object.hasOwn(routes, topic)) {
    return {passed: null, kind: 'Written practice', output: 'Use the explanation and linked lab to assess this topic.'};
  }
  if (typeof code !== 'string' || !code.trim()) {
    return {passed: null, kind: 'Waiting for code', output: 'Enter a solution and then run the checks.'};
  }
  if (!local) {
    if (topic === 'SQL') return assessPublicSql(code);
    return {passed: null, kind: 'Local execution required', output: 'Open Interview Studio through the loopback runner to use the private checks.'};
  }
  const [path, language, kind] = routes[topic];
  try {
    const response = await fetch('/api/' + path, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({language, code})
    });
    const data = await response.json();
    const passed = typeof data.passed === 'boolean' ? data.passed :
      response.status === 400 ? false : null;
    return {
      passed,
      kind: response.ok ? kind : 'Submission status · ' + kind,
      output: [data.error, data.output].filter(Boolean).join('\n') || 'No result was returned.'
    };
  } catch {
    return {passed: null, kind: 'Runner unavailable', output: 'The local runner did not return a result.'};
  }
}
