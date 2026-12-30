const FEATURES = [
  ['income', 'Income', true], ['age', 'Age', true], ['occupation', 'Occupation', true],
  ['repayment_history', 'Repayment history', true], ['loan_amount', 'Loan amount', false],
  ['contact_list', 'Phone contacts', true], ['call_logs', 'Call logs', false],
  ['media_files', 'Photos and files', false], ['biometric', 'Face or fingerprint', false],
];
const $ = (id) => document.getElementById(id);
const label = Object.fromEntries(FEATURES.map(([id, name]) => [id, name.toLowerCase()]));

for (const [id, name, on] of FEATURES) {
  const box = Object.assign(document.createElement('input'), { type: 'checkbox', value: id, checked: on });
  const text = Object.assign(document.createElement('span'), { textContent: name });
  const wrap = document.createElement('label');
  wrap.append(box, text);
  $('chips').append(wrap);
}

function show(state, verdict, why) {
  $('answer').dataset.state = state;
  $('verdict').textContent = verdict;
  $('why').textContent = why;
}

let latest = 0;
async function check() {
  const turn = ++latest;
  const features = [...$('chips').querySelectorAll('input:checked')].map((i) => i.value);
  let result;
  try {
    const res = await fetch('/api/check', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ features, hide: $('hide').checked }),
    });
    if (!res.ok) throw new Error(String(res.status));
    result = await res.json();
  } catch {
    if (turn !== latest) return;
    $('rules').replaceChildren();
    $('proof').hidden = true;
    show('waiting', 'No answer', 'The checker could not be reached. Change a choice to try again.');
    return;
  }
  if (turn !== latest) return; // a newer choice is already being checked

  const broken = result.rules.filter((r) => !r.ok).length;
  if (result.passed) show('go', 'It passes', `All three rules proved in ${result.ms} ms. Fairness and accuracy checks would come next.`);
  else if (result.hidden.length) show('stop', 'Caught lying', `The paperwork leaves out ${result.hidden.map((f) => label[f]).join(', ')}. The model file still uses it.`);
  else show('stop', 'Blocked', `It breaks ${broken} of 3 rules, so it cannot be deployed.`);

  $('rules').replaceChildren(...result.rules.map((r) => {
    const row = document.createElement('li');
    row.append(
      Object.assign(document.createElement('i'), { textContent: r.ok ? '✓' : '✕' }),
      Object.assign(document.createElement('span'), { textContent: `${r.meaning} (${r.paragraph})` }),
    );
    return row;
  }));
  const found = result.rules.filter((r) => r.counterexample).map((r) => ({ rule: r.paragraph, values: r.counterexample }));
  $('proof').hidden = !found.length;
  $('raw').textContent = JSON.stringify(found, null, 2);
}
document.addEventListener('change', check);
check();
