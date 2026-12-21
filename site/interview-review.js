const patterns = {
  'Code quality': [/\b(test|tests|assert|validation|validate|type|types)\b/i,/\b(error|exception|invalid|edge case|readable|maintainable)\b/i],
  Performance: [/latency|throughput|complexity|shuffle|duration|memory|cache|cost|response time/i,/measure|benchmark|profil|p95|p99|\bms\b|percentile|execution plan/i],
  Scalability: [/scale|partition|shard|parallel|worker|executor|replica/i,/skew|limit|hot key|bottleneck|capacity|backpressure|saturat/i],
  Reliability: [/fail|outage|crash|duplicate|missing|corrupt|drift/i,/retry|replay|rollback|recover|idempoten|checkpoint|restore|reconcile/i],
  Communication: [/because|therefore|so that|for example|which means|as a result/i,/however|instead|whereas|trade.off|alternativ|otherwise|but /i],
  'Problem solving': [/assum|hypothes|first|suspect|isolate|diagnos|root cause/i,/verify|check|test|compare|confirm|validate|monitor/i],
};
export const criteria=['Technical accuracy',...Object.keys(patterns)];
export function missing(q){
  const text=(q.answer+' '+q.response).toLowerCase();
  return q.keys.filter(k=>!text.includes(k.toLowerCase()));
}
export function follow(q){
  if(q.result?.passed===false) return 'The check failed. Give the smallest input that exposes your bug. What should the output be?';
  if(!q.answer.trim())return 'What assumption would you clarify first, and how could you test it?';
  const gap=missing({...q,response:''})[0];
  if(gap)return 'You have not addressed “'+gap+'” explicitly. How would it affect your design? '+q.follow;
  return 'Now change one constraint. '+q.follow;
}
export function evaluate(q){
  const text=q.answer+' '+q.response;
  const written=!!text.trim();
  const signals=Object.fromEntries(Object.entries(patterns).map(([k,p])=>[k,p.map(r=>text.match(r)?.[0]).filter(Boolean)]));
  const matched=q.keys.filter(k=>!missing(q).includes(k));
  const scores={'Technical accuracy':written?Math.round(100*matched.length/q.keys.length):null};
  for(const [key,hits] of Object.entries(signals)){
    scores[key]=written && (key!=='Code quality'||q.coding)?hits.length*50:null;
  }
  return {scores,signals,matched};
}
export function summary(round){
  return Object.fromEntries(criteria.map(key=>{
    const values=round.questions.map(q=>evaluate(q).scores[key]).filter(v=>v!==null);
    return [key,values.length?Math.round(values.reduce((a,b)=>a+b,0)/values.length):null];
  }));
}
export function priorities(round){
  const weight=q=>q.result?.passed===false?0:!q.answer.trim()?1:2+evaluate(q).scores['Technical accuracy'];
  return [...round.questions].sort((a,b)=>weight(a)-weight(b));
}
