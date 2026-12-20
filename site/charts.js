// The caller checks the entire result against the exercise before charting it.
export function drawResult(root, id, rows) {
  const format = new Intl.NumberFormat('en-US', {maximumFractionDigits: 2});
  const money = n => (n / 100).toFixed(2);
  const node = (tag, text) => {
    const child = document.createElement(tag);
    if (text !== undefined) child.textContent = text;
    return child;
  };
  function bars(title, pairs, unit = '', scale = 0) {
    const max = Math.max(scale, ...pairs.map(([,n]) => n), 1);
    root.append(node('h3',title));
    for (const [label,n] of pairs) {
      const line = node('div');
      const track = node('span');
      const fill = node('i');
      fill.style.width = (100*n/max)+'%';
      track.append(fill);
      line.append(node('small',label), track, node('b',unit === 'money' ? money(n) : format.format(n)+unit));
      root.append(line);
    }
  }
  const first = rows[0];
  const ordered = [...rows].sort((a,b) => String(a[0]).localeCompare(String(b[0])) || a[1]-b[1]);
  switch (id) {
    case 'funnel':
      bars('First session · distinct players', ['Entered','Started','Completed','Paid'].map((s,i)=>[s,first[i]]));
      root.append(node('p', format.format(100*first[3]/first[0])+'% of entrants paid. Where would you investigate the largest drop?'));
      break;
    case 'actives':
      bars('Overlapping activity windows · players', ['1 day','7 days','30 days'].map((s,i)=>[s,first[i]]));
      break;
    case 'monetization':
      root.append(node('strong',money(first[3])+' in 14-day revenue · '+first[1]+' paying players'));
      bars('Revenue per player · currency units', [['ARPU',first[4]],['ARPPU',first[5]],['Observed LTV14',first[6]]], 'money');
      root.append(node('p','ARPU divides by '+first[0]+' active players. ARPPU uses paying players only. Observed LTV14 includes all '+first[2]+' signups.'));
      break;
    case 'experiment':
      bars('Conversion by variant · descriptive only',ordered.map(r=>[r[0]+' · '+r[2]+'/'+r[1],r[3]]),'%',100);
      break;
    case 'segments':
      bars('Segment revenue · currency units', ordered.map(r=>[r[0],r[2]]),'money');
      break;
    case 'windows':
      bars('Top five players by revenue · currency units',ordered.sort((a,b)=>b[1]-a[1]).slice(0,5).map(r=>r.slice(0,2)),'money');
      break;
    case 'churn':
      bars('Player status · people',ordered);
      break;
    case 'sessions': {
      const bins = [0,0,0,0];
      for (const r of rows) bins[Math.min(3,Math.floor((r[2]-1)/3))]++;
      bars('Session count by number of events',['1–3','4–6','7–9','10+'].map((s,i)=>[s,bins[i]]));
      break;
    }
    case 'retention':
      bars('Return rate by signup week and day',ordered.map(r=>[r[0].slice(5)+' · D'+r[1], r[4]]),'%',100);
      break;
    case 'economy': {
      const total = i => rows.reduce((n,r)=>n+r[i],0);
      bars('Virtual coins · net change '+format.format(total(3)),[['Earned',total(1)],['Spent',Math.abs(total(2))]]);
      break;
    }
    case 'optimize':
      root.append(node('strong',first[0]+' purchases × '+money(first[1]/first[0])+' average ≈ '+money(first[1])+' currency units'));
      root.append(node('p','Compare scan filters in both plans. Equal totals alone cannot establish a speedup.'));
      break;
  }
  root.append(node('small','Verified query result · synthetic data · 100 cents = 1 currency unit'));
}
