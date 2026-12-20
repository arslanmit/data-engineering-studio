// Axis bounds round up to the next 1, 2 or 5 at the data's order of magnitude.
function scaleMaximum(values) {
  const largest = Math.max(1, ...values);
  const magnitude = 10 ** Math.floor(Math.log10(largest));
  const step = [1, 2, 5, 10].find(bound => bound * magnitude >= largest);
  return step * magnitude;
}

// The caller checks the entire result against the exercise before charting it.
export function drawResult(root, id, rows) {
  const number = new Intl.NumberFormat('en-US', {maximumFractionDigits: 2});
  const currency = new Intl.NumberFormat('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const percent = value => number.format(value) + '%';
  const money = value => value / 100;
  const node = (tag, text) => {
    const child = document.createElement(tag);
    if (text !== undefined) child.textContent = text;
    return child;
  };

  const figure = node('figure');
  figure.className = 'result-figure';
  figure.setAttribute('aria-labelledby', 'result-chart-title');
  figure.setAttribute('aria-describedby', 'result-chart-note result-chart-source');
  const heading = node('h3');
  heading.id = 'result-chart-title';
  const note = node('p');
  note.id = 'result-chart-note';
  const source = node('figcaption', 'Verified query result · Synthetic gaming dataset');
  source.id = 'result-chart-source';
  figure.append(heading, note);

  function bars(title, context, pairs, {unit, format = number.format, max = scaleMaximum(pairs.map(([,value]) => value))}) {
    heading.textContent = title;
    note.textContent = context;

    const axis = node('div');
    axis.className = 'chart-axis';
    const ticks = node('span');
    ticks.setAttribute('aria-hidden', 'true');
    ticks.append(node('span', format(0)), node('span', format(max)));
    axis.append(node('span', unit), ticks);
    const list = node('ul');
    list.className = 'chart-bars';
    list.setAttribute('role', 'list');
    for (const [label, value] of pairs) {
      const line = node('li');
      const track = node('span');
      track.className = 'chart-track';
      track.setAttribute('aria-hidden', 'true');
      const fill = node('span');
      fill.className = 'chart-fill';
      fill.style.width = (100 * value / max) + '%';
      track.append(fill);
      line.append(node('span', label), track, node('strong', format(value)));
      list.append(line);
    }
    figure.append(axis, list);
  }

  const first = rows[0];
  const ordered = [...rows].sort((a, b) => String(a[0]).localeCompare(String(b[0])) || a[1]-b[1]);
  const amounts = {unit: 'Currency units', format: currency.format};
  const rate = {unit: 'Share (%)', format: percent, max: 100};
  switch (id) {
    case 'funnel': {
      const paid = percent(100 * first[3] / first[0]);
      const steps = ['Session opened', 'Level started', 'Level completed', 'Purchased'];
      bars('First-session funnel', paid + ' of entrants purchased. Each step follows the previous one within the first 30 minutes.',
        steps.map((label, i) => [label, first[i]]), {unit: 'Distinct players'});
      break;
    }
    case 'actives':
      bars('Active players in overlapping windows', 'All windows end on 15 Feb 2026 UTC. Each player counts once per window.',
        ['DAU · 1 day', 'WAU · 7 days', 'MAU · 30 days'].map((label, i) => [label, first[i]]), {unit: 'Distinct players'});
      break;
    case 'monetization':
      bars('Observed 14-day revenue per player',
        currency.format(money(first[3])) + ' total currency units from ' + number.format(first[1]) + ' paying players in the January signup cohort.',
        [[`ARPU · ${first[0]} active`, money(first[4])], [`ARPPU · ${first[1]} payers`, money(first[5])],
          [`Observed LTV14 · ${first[2]} signups`, money(first[6])]], amounts);
      break;
    case 'experiment':
      bars('First-week purchase conversion by variant', 'Counts show payers out of eligible assigned players by 15 Feb 2026. Differences are descriptive.',
        ordered.map(r => [`${r[0]} · ${r[2]}/${r[1]}`, r[3]]), rate);
      break;
    case 'segments':
      bars('Purchase revenue by player segment', 'Segments use observed purchase activity. High spenders recorded at least 9.99 currency units.',
        ordered.sort((a, b) => b[2] - a[2]).map(r => [`${r[0]} · ${r[1]} players`, money(r[2])]), amounts);
      break;
    case 'windows':
      bars('Top five players by purchase revenue', 'Equal totals share a rank. Player ID breaks ties in the display order.',
        ordered.sort((a, b) => b[1] - a[1]).slice(0, 5).map(r => [r[0], money(r[1])]), amounts);
      break;
    case 'churn':
      bars('Player status under the 14-day inactivity rule', 'Players signed up by 1 Feb 2026, with observed activity through 15 Feb UTC.',
        ordered.sort((a, b) => b[1] - a[1]), {unit: 'Players'});
      break;
    case 'sessions': {
      const bins = [0, 0, 0, 0];
      for (const row of rows) bins[Math.min(3, Math.floor((row[2] - 1) / 3))]++;
      bars('Sessions by number of events', 'A new session starts after more than 30 minutes of inactivity.',
        ['1–3 events', '4–6 events', '7–9 events', '10+ events'].map((label, i) => [label, bins[i]]), {unit: 'Sessions'});
      break;
    }
    case 'retention':
      bars('Return rate by signup week and day', 'Counts show returns out of players eligible for each day. Observation ends on 15 Feb 2026 UTC.',
        ordered.map(r => [`${r[0]} · day ${r[1]} · ${r[3]}/${r[2]}`, r[4]]), rate);
      break;
    case 'economy': {
      const total = column => rows.reduce((sum, row) => sum + row[column], 0);
      bars('Virtual coin flows', `Earned minus spent equals ${number.format(total(3))} net coins across the observed days.`,
        [['Earned', total(1)], ['Spent', total(2)]], {unit: 'Coins'});
      break;
    }
    case 'optimize': {
      heading.textContent = 'February 2026 purchases';
      note.textContent = 'Use the execution plans to compare scan filters and rows processed.';
      const facts = node('dl');
      facts.className = 'chart-facts';
      facts.append(node('dt', 'Purchase count'), node('dd', number.format(first[0])),
        node('dt', 'Revenue (currency units)'), node('dd', currency.format(money(first[1]))));
      figure.append(facts);
      break;
    }
    default:
      return;
  }

  figure.append(source);
  root.append(figure);
}
