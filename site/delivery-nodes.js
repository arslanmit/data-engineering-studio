// The simulator shows names and evidence in each language. The other words belong to the technical diagrams, which are in English.
export const delivery = [
  {
    id: 'terraform',
    title: 'Terraform',
    summary: 'Trace a local Traffic Storm exercise from module input to empty state. Terraform records worker and routing settings in a built-in resource, then a Python simulation measures the effect of those settings on synthetic traffic.',
    proof: 'docs/evidence/ACADEMY.md',
    steps: [
      {
        name: {en: 'Call the traffic module', de: 'Das Traffic-Modul aufrufen', tr: 'Trafik modülünü çağır'},
        edge: '',
        detail: 'The root input contains worker count and routing. Terraform passes both settings to the local module, which owns the terraform_data resource.',
        code: `module "traffic" {
  source = "./modules/traffic"

  traffic = var.traffic
}`,
        file: 'infra/main.tf',
        evidence: {en: 'The recorded baseline applied one worker with skewed routing and left 600 synthetic events queued.', de: 'Die aufgezeichnete Ausgangslage war ein Worker mit ungleicher Verteilung. In der Queue blieben 600 synthetische Events liegen.', tr: 'Kaydedilen ilk ayar tek işleyici ve dengesiz dağıtımdı. Kuyrukta 600 uydurma olay kaldı.'},
        failure: 'A developer points the root module at a directory that does not contain the traffic module.',
        action: 'Check the module source relative to the root configuration. Restore the module path, then initialize the disposable configuration again.',
      },
      {
        name: {en: 'Validate the inputs', de: 'Die Eingaben validieren', tr: 'Girdileri doğrula'},
        edge: 'Worker count and routing',
        detail: 'The child module accepts whole worker counts from one to four and the balanced or skewed routing strategy. Invalid combinations fail at planning time.',
        code: `  validation {
    condition     = try(var.traffic.workers == floor(var.traffic.workers) && var.traffic.workers >= 1 && var.traffic.workers <= 4, false)
    error_message = "Choose a whole worker count from one to four."
  }`,
        file: 'infra/modules/traffic/main.tf',
        evidence: {en: 'Five Terraform tests passed in the local evidence, covering two valid profiles and rejection of fractional workers, out-of-range workers, and unknown routing.', de: 'Im lokalen Nachweis sind fünf Terraform-Tests erfolgreich durchgelaufen. Sie decken zwei gültige Profile ab und zeigen, dass Kommazahlen bei den Workern, eine Worker-Zahl außerhalb des Bereichs und eine unbekannte Verteilung abgelehnt werden.', tr: 'Yerel kanıtta beş Terraform testi geçti. Bu testler iki geçerli profili deniyor. Küsuratlı ya da aralık dışı işleyici sayısının ve bilinmeyen bir dağıtımın reddedildiğini de gösteriyor.'},
        failure: 'An input file specifies 1.5 workers or a routing strategy called round-robin.',
        action: 'Correct the input file to use an allowed worker count and routing strategy. Rerun the input tests before preparing the saved plan.',
      },
      {
        name: {en: 'Save and inspect a plan', de: 'Einen Plan speichern und ansehen', tr: 'Planı kaydet ve incele'},
        edge: 'Validated profile',
        detail: 'The initial plan creates the built-in resource in disposable local state. The tuned plan changes two input fields. The lifecycle check inspects its JSON resource actions for one in-place update.',
        code: `expect_plan_exit 2 -var-file=examples/tuned.tfvars -out="$scratch/tuned.tfplan"
tf show -json "$scratch/tuned.tfplan" > "$scratch/tuned-plan.json"`,
        file: 'infra/check.sh',
        evidence: {en: 'The passing lifecycle check required the tuned plan to contain exactly one resource change with action update.', de: 'Die Prüfung des Lebenszyklus war erfolgreich. Sie verlangte, dass der Plan mit den neuen Einstellungen genau eine Ressource ändert, und zwar mit der Aktion update.', tr: 'Yaşam döngüsü kontrolü, yeni ayarların planında yalnızca bir kaynağın yerinde güncellenmesini şart koştu ve geçti.'},
        failure: 'The tuned plan unexpectedly proposes deleting and recreating the configuration resource.',
        action: 'Review the saved plan and resource addresses. Check whether the module path, state, or configuration changed, and create a new plan after the discrepancy is resolved.',
      },
      {
        name: {en: 'Apply and compare', de: 'Anwenden und vergleichen', tr: 'Uygula ve karşılaştır'},
        edge: 'Saved plan',
        detail: 'Terraform applies the exact saved plan. The output JSON configures the traffic simulation. A second plan checks idempotence by requiring a detailed exit code of zero.',
        code: `tf apply -input=false -no-color "$scratch/tuned.tfplan"
tf output -json traffic | python3 -m infra.traffic > "$scratch/tuned.json"
expect_plan_exit 0 -var-file=examples/tuned.tfvars`,
        file: 'infra/check.sh',
        evidence: {en: 'Two balanced workers drained the synthetic queue at second 9 with 24 simulated cost units. The subsequent plan was empty.', de: 'Zwei gleichmäßig ausgelastete Worker leerten die synthetische Queue in Sekunde 9, mit 24 simulierten Kosteneinheiten. Der nächste Plan war leer.', tr: 'Dengeli iki işleyici uydurma kuyruğu 9. saniyede boşalttı. Simülasyondaki maliyet 24 birimdi. Ardından gelen plan boştu.'},
        failure: 'Someone changes the state between the plan and apply, making the saved plan stale.',
        action: 'Review the current state and prepare a fresh plan with the tuned inputs. Inspect the proposed actions and apply the new saved plan.',
      },
      {
        name: {en: 'Destroy and verify', de: 'Löschen und prüfen', tr: 'Sil ve doğrula'},
        edge: 'Applied state',
        detail: 'The exercise destroys its local configuration resource, verifies that no resource address remains in state, and removes the temporary directory through an exit trap.',
        code: `tf destroy -auto-approve -input=false -no-color -var-file=examples/tuned.tfvars
state_resources=$(tf state list)
if [[ -n $state_resources ]]; then
    printf 'Terraform still tracks resources after destroy.\\n' >&2
    exit 1
fi`,
        file: 'infra/check.sh',
        evidence: {en: 'The recorded lifecycle finished with an empty Terraform state after destruction.', de: 'Der aufgezeichnete Lebenszyklus endete nach dem Löschen mit einem leeren Terraform-State.', tr: 'Kaydedilen yaşam döngüsü, silme işleminden sonra boş bir Terraform state’iyle bitti.'},
        failure: 'The state list still contains a tracked resource after the destroy step.',
        action: 'Treat cleanup as failed. Inspect the tracked address and destroy the remaining exercise resource within the isolated configuration. Verify the state again before discarding the directory.',
      },
    ],
  },
  {
    id: 'ci',
    title: 'CI/CD',
    summary: 'Follow a commit through parallel checks, a conditional release gate, a Pages artifact, and public revision verification. The diagram reflects the Portfolio CI workflow and its reusable Pages workflow.',
    proof: 'docs/evidence/ACADEMY.md',
    steps: [
      {
        name: {en: 'Start Portfolio CI', de: 'Portfolio CI starten', tr: 'CI iş akışını başlat'},
        edge: '',
        detail: 'A push to main or a pull request targeting main starts checks. A manual dispatch can exercise the same workflow and optionally enable the failing-data rehearsal.',
        code: `on:
  push:
    branches: [main]
  pull_request:
    branches: [main]
  workflow_dispatch:`,
        file: '.github/workflows/ci.yml',
        evidence: {en: 'The hosted delivery exercise recorded a normal push and a manually dispatched rehearsal against the same public commit.', de: 'Die Übung auf GitHub hat zum selben öffentlichen Commit einen normalen Push und eine von Hand gestartete Probe aufgezeichnet.', tr: 'GitHub’da çalışan alıştırma, herkese açık aynı commit için normal bir push’u ve elle başlatılan bir provayı kaydetti.'},
        failure: 'A developer pushes to a feature branch without opening a pull request.',
        action: 'Open a pull request targeting main so its configured check trigger runs.',
      },
      {
        name: {en: 'Run parallel checks', de: 'Prüfungen parallel ausführen', tr: 'Kontrolleri aynı anda çalıştır'},
        edge: 'Workflow run and commit',
        detail: 'Python and Chromium, Airflow Bronze scheduling, Scala contract and replay, Terraform lifecycle, isolated Spark/Delta replay, the dbt warehouse backfill and the release gate each report a result. The shown Python command is one check within the full suite.',
        code: `      - name: Verify data pipeline and simulation
        if: matrix.part == 'python'
        run: python -m unittest discover -s tests -v`,
        file: '.github/workflows/ci.yml',
        evidence: {en: 'All four gates passed on the recorded normal push. In the rehearsal, the Python assertion failed when only two of seven packets qualified.', de: 'Beim aufgezeichneten normalen Push waren alle vier Gates erfolgreich. In der Probe schlug die Python-Assertion fehl, weil nur zwei von sieben Paketen gültig waren.', tr: 'Kaydedilen normal push’ta dört kapının hepsi geçti. Provada yedi veri paketinden yalnızca ikisi uygun çıkınca Python kontrolü başarısız oldu.'},
        failure: 'The packet assertion fails while Scala, Terraform, and Airflow succeed.',
        action: 'Inspect the rejected records and the expected count. Correct the validator, inputs, or rehearsal settings as appropriate and rerun the checks.',
      },
      {
        name: {en: 'Evaluate the release gate', de: 'Das Release Gate auswerten', tr: 'Yayın kapısına bak'},
        edge: 'Seven check conclusions',
        detail: 'The release job depends on all seven checks and is eligible only for the main branch outside a pull request event. It delegates publication to the reusable Pages workflow.',
        code: `  release:
    needs: [test, airflow, scala, terraform, delta, warehouse, gate, cluster]
    if: github.ref == 'refs/heads/main' && github.event_name != 'pull_request'`,
        file: '.github/workflows/ci.yml',
        evidence: {en: 'The recorded failure rehearsal skipped release and left the successful public revision in place.', de: 'Bei der aufgezeichneten Fehlerprobe wurde das Release übersprungen, und die letzte erfolgreiche Revision blieb online.', tr: 'Kaydedilen hata provasında yayın atlandı ve yayındaki başarılı sürüm yerinde kaldı.'},
        failure: 'A pull request passes all seven checks but has a skipped release job.',
        action: 'Confirm the workflow event and branch. Merge through review to trigger the gated release from main.',
      },
      {
        name: {en: 'Build the Pages artifact', de: 'Das Pages-Artefakt bauen', tr: 'Pages paketini oluştur'},
        edge: 'Approved release conditions',
        detail: 'The Pages build bundles browser DuckDB, writes static output to _site, and saves the workflow commit in revision.txt. The upload makes that directory available to the publishing job.',
        code: `      - name: Build public site
        run: |
          python3 scripts/build_site.py --output _site
          printf '%s\\n' "$GITHUB_SHA" > _site/revision.txt`,
        file: '.github/workflows/pages.yml',
        evidence: {en: 'The normal push record shows a successful Pages build followed by publication of the matching public SHA.', de: 'Die Aufzeichnung des normalen Pushs zeigt einen erfolgreichen Pages-Build. Danach wurde der passende SHA veröffentlicht.', tr: 'Normal push’un kaydı, başarılı bir Pages derlemesini ve ardından aynı SHA’nın yayımlandığını gösteriyor.'},
        failure: 'The site generator exits before completing _site.',
        action: 'Inspect the build log, fix the broken input or asset, and require a successful artifact build before the publish job.',
      },
      {
        name: {en: 'Publish and check the SHA', de: 'Veröffentlichen und den SHA prüfen', tr: 'Yayımla ve SHA’yı kontrol et'},
        edge: 'Built Pages artifact',
        detail: 'The publish job deploys the artifact, then polls the public URL for the expected revision and the Academy entry point.',
        code: `          for attempt in {1..18}; do
            if curl -fsSL --max-time 10 "\${URL%/}/revision.txt?sha=$GITHUB_SHA" | grep -Fxq "$GITHUB_SHA" &&
               curl -fsSL --max-time 10 "\${URL%/}/learn.html?sha=$GITHUB_SHA" | grep -Fq 'learn.js'; then
              exit 0`,
        file: '.github/workflows/pages.yml',
        evidence: {en: 'The recorded publish job checked the public SHA. A separate Chromium session verified the deployed Academy.', de: 'Der aufgezeichnete Publish-Job hat den öffentlichen SHA geprüft. Eine eigene Chromium-Sitzung hat die ausgerollte Akademie geprüft.', tr: 'Kaydedilen yayın işi, yayındaki SHA’yı kontrol etti. Ayrı bir Chromium oturumu da yayımlanan Akademi’yi doğruladı.'},
        failure: 'After the job publishes, the public revision check still reports an older SHA.',
        action: 'Inspect the Pages deployment and artifact, then confirm the exact public revision again. If the new release is faulty, review a revert and run the same gates on the replacement main commit.',
      },
    ],
  },
];
