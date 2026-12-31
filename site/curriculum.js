import {topics} from './topics.js';

// Choices keep their position across languages. The index points to the correct choice.
export const lessons = [
  {
    id: 'scala', title: 'Scala', mission: 'packets', source: 'scala/README.md',
    code: `def validateLevel(level: Int): Either[String, Int] =
  if level >= 1 && level <= 999 then Right(level)
  else Left("invalid_level")

bash scala/demo.sh packets
bash scala/demo.sh replay`,
    en: {
      goal: 'Can this event enter the game funnel?',
      concept: 'A level must be a JSON integer from 1 to 999. Converting a string silently hides a client bug. Keep the rejected record and reason so analysts can trace a drop in completions.',
      implement: 'After decoding, Either carries a rejection on the left or a valid value on the right. Try a boundary value in this Scala example. Run the commands separately in the repository to check the complete contract.',
      engineer: 'Route each record to a valid stream or quarantine. Commit a partition offset only after all earlier outputs are durable. A lost acknowledgment can cause replay. Defend revenue with a unique transaction key and compare the cost of deduplication with the cost of a wrong KPI.',
      hint: 'Check the JSON type before checking the numeric range.',
      practice: ['A client sends level "6". What should the validator do?', 'Accept the string', 'Quarantine with invalid_level', 'Replace it with level 1', 1, 'Quotes make this a string. Quarantine preserves evidence and avoids changing completion rates.'],
      challenge: ['A sale is durable but its acknowledgment is lost. How do you recover?', 'Skip the offset', 'Insert every retry as a new sale', 'Replay from the committed offset and deduplicate by transaction ID', 2, 'Replay covers the uncertain write. A stable key prevents charging revenue twice.'],
    },
    de: {
      goal: 'Darf dieses Event in den Spiel-Funnel?',
      concept: 'Ein Level muss eine ganze JSON-Zahl von 1 bis 999 sein. Wer einen String stillschweigend umwandelt, versteckt einen Fehler im Client. Hebe den abgelehnten Datensatz mit seinem Grund auf. Dann lässt sich zurückverfolgen, warum plötzlich weniger Level geschafft werden.',
      implement: 'Nach dem Dekodieren trägt Either links eine Ablehnung oder rechts einen gültigen Wert. Probiere in diesem Scala-Beispiel einen Grenzwert aus. Um den ganzen Vertrag zu prüfen, führe zusätzlich die Befehle im Repository aus.',
      engineer: 'Leite jeden Datensatz in einen gültigen Stream oder in die Quarantäne. Committe den Offset einer Partition erst, wenn alle früheren Ausgaben dauerhaft gespeichert sind. Geht eine Bestätigung verloren, kann dasselbe Event noch einmal kommen. Schütze den Umsatz mit einem eindeutigen Transaktionsschlüssel. Vergleiche, was das Deduplizieren kostet und was ein falscher KPI kostet.',
      hint: 'Prüfe erst den JSON-Typ, dann den Zahlenbereich.',
      practice: ['Ein Client sendet das Level "6". Was soll der Validator tun?', 'Den String annehmen', 'Mit invalid_level in die Quarantäne schicken', 'Durch Level 1 ersetzen', 1, 'Die Anführungszeichen machen daraus einen String. Die Quarantäne bewahrt den Nachweis, und die Abschlussquote bleibt unverfälscht.'],
      challenge: ['Ein Verkauf ist gespeichert, aber die Bestätigung ging verloren. Wie machst du weiter?', 'Den Offset überspringen', 'Jeden neuen Versuch als neuen Verkauf eintragen', 'Ab dem committeten Offset erneut verarbeiten und über die Transaktions-ID deduplizieren', 2, 'Das erneute Verarbeiten deckt den unsicheren Schreibvorgang ab. Ein stabiler Schlüssel verhindert, dass der Umsatz doppelt zählt.'],
    },
    tr: {
      goal: 'Bu olay oyun hunisine girebilir mi?',
      concept: 'Bölüm numarası 1–999 arasında bir JSON tam sayısı olmalı. Metni sessizce sayıya çevirmek istemci hatasını gizler. Tamamlama oranı düştüğünde kaynağını bulmak için reddedilen kaydı gerekçesiyle sakla.',
      implement: 'Veri çözümlendikten sonra Either solda ret nedenini, sağda geçerli değeri taşır. Örnekte sınır değerlerini dene. Sözleşmenin tamamını sınamak için alttaki komutları depoda ayrı çalıştır.',
      engineer: 'Olayı geçerli akışa veya karantinaya yönlendir. Bölümde önceki tüm çıktılar kalıcı olunca offset’i kaydet. Onay kaybolursa olay tekrar gelebilir. Geliri işlem kimliğiyle tekilleştir. Bu maliyeti yanlış KPI’ın etkisiyle karşılaştır.',
      hint: 'Sayı aralığından önce JSON tipini kontrol et.',
      practice: ['İstemci bölüm numarası olarak "6" gönderdi. Ne yaparsın?', 'Metni kabul ederim', 'invalid_level gerekçesiyle karantinaya alırım', '1 ile değiştiririm', 1, 'Tırnaklar değeri metne dönüştürür. Karantina kanıtı korur ve tamamlama oranını bozmaz.'],
      challenge: ['Satış kaydedildi ama onay kayboldu. Nasıl kurtarırsın?', 'Offset’i atlarım', 'Her denemeyi yeni satış olarak eklerim', 'Kayıtlı offset’ten tekrar işler, işlem kimliğiyle tekilleştiririm', 2, 'Tekrar işleme belirsiz yazmayı kapsar. Sabit anahtar gelirin iki kez sayılmasını önler.'],
    },
  },
  {
    id: 'terraform', title: 'Terraform', mission: 'traffic', source: 'infra/README.md',
    code: 'bash infra/check.sh',
    en: {
      goal: 'Can the queue drain within budget?',
      concept: 'Terraform records the desired configuration in code. Compare a single worker with skewed routing against two balanced workers. Drain by second 10 and spend at most 36 simulated worker-seconds.',
      implement: 'The local module validates inputs and stores the configuration in terraform_data. The check script applies it to disposable state, passes outputs to the Python traffic model, verifies a second plan is empty and destroys the fixture.',
      engineer: 'Review replacement versus update before approval. Use separate state, locking and least privilege per environment. Unexpected drift calls for investigating the actual resource before changing configuration or importing it. A larger warehouse may finish faster and still cost more.',
      hint: 'Check both the deadline and the budget. A worker costs 12 units per trace.',
      practice: ['Which plan can meet both limits?', 'Two workers, balanced', 'One worker, skewed', 'Four workers, balanced', 0, 'Two balanced workers drain at second 9 for 24 units. Four workers cost 48. One leaves 600 events.'],
      challenge: ['After apply, what proves the same configuration has converged?', 'A successful init', 'A second plan with detailed exit code 0', 'A second plan with exit code 2', 1, 'With -detailed-exitcode, 0 means no changes, 2 means a diff and 1 means an error.'],
    },
    de: {
      goal: 'Leert sich die Queue im Rahmen des Budgets?',
      concept: 'Terraform hält die gewünschte Konfiguration im Code fest. Vergleiche einen Worker mit ungleich verteilten Events und zwei gleichmäßig ausgelastete Worker. Die Queue soll spätestens in Sekunde 10 leer sein und höchstens 36 simulierte Worker-Sekunden kosten.',
      implement: 'Das lokale Modul prüft die Eingaben und speichert die Konfiguration in terraform_data. Das Prüfskript wendet sie auf einen Wegwerf-State an, gibt die Outputs an das Lastmodell in Python weiter, prüft, dass ein zweiter Plan leer ist, und räumt die Testressource wieder ab.',
      engineer: 'Prüfe vor der Freigabe, ob Terraform eine Ressource nur ändert oder ersetzt. Gib jeder Umgebung einen eigenen State mit Locking und möglichst wenigen Rechten. Bei unerwartetem Drift sieh dir erst die echte Ressource an, bevor du die Konfiguration änderst oder die Ressource importierst. Ein größeres Warehouse ist vielleicht schneller fertig und trotzdem teurer.',
      hint: 'Achte auf die Frist und auf das Budget. Ein Worker kostet 12 Einheiten pro Lauf.',
      practice: ['Welcher Plan hält beide Grenzen ein?', 'Zwei Worker, gleichmäßig verteilt', 'Ein Worker, ungleich verteilt', 'Vier Worker, gleichmäßig verteilt', 0, 'Zwei gleichmäßig ausgelastete Worker leeren die Queue in Sekunde 9 für 24 Einheiten. Vier Worker kosten 48. Bei einem bleiben 600 Events übrig.'],
      challenge: ['Woran erkennst du nach dem Apply, dass die Umgebung der Konfiguration entspricht?', 'An einem erfolgreichen init', 'An einem zweiten Plan mit dem detaillierten Exit-Code 0', 'An einem zweiten Plan mit Exit-Code 2', 1, 'Mit -detailed-exitcode bedeutet 0 keine Änderungen, 2 einen Unterschied und 1 einen Fehler.'],
    },
    tr: {
      goal: 'Kuyruk bütçe içinde boşalabilir mi?',
      concept: 'Terraform hedef yapılandırmayı kodda tanımlar. Dengesiz dağılımlı tek işleyiciyi dengeli iki işleyiciyle karşılaştır. Hedef, en geç 10. saniyede kuyruğu boşaltmak ve 36 işleyici-saniye bütçesini aşmamak.',
      implement: 'Yerel modül girdileri doğrular ve yapılandırmayı terraform_data ile saklar. Betik geçici state’e uygular, çıktıyı Python trafik modeline verir, ikinci planın boş olduğunu kontrol eder ve test kaynağını siler.',
      engineer: 'Onay öncesi kaynağın değişeceğini mi yoksa yeniden kurulacağını mı incele. Her ortamda ayrı state, kilitleme ve asgari yetki kullan. Beklenmeyen farkta önce gerçek kaynağı araştır. Büyük bir veri ambarı daha hızlı ve daha pahalı olabilir.',
      hint: 'Süreyi ve maliyeti birlikte değerlendir. Her işleyici 12 birim tüketir.',
      practice: ['Hangi plan iki sınırı da karşılar?', 'İki işleyici, dengeli', 'Bir işleyici, dengesiz', 'Dört işleyici, dengeli', 0, 'Dengeli iki işleyici kuyruğu 9. saniyede 24 birime boşaltır. Dört işleyici 48 birim harcar. Tek işleyicide 600 olay kalır.'],
      challenge: ['Apply sonrasında aynı yapılandırmanın hedefe ulaştığını ne gösterir?', 'Başarılı init', 'İkinci planın ayrıntılı çıkış kodunun 0 olması', 'İkinci planın çıkış kodunun 2 olması', 1, '-detailed-exitcode ile 0 değişiklik yok, 2 fark var, 1 hata anlamına gelir.'],
    },
  },
  {
    id: 'ci', title: 'CI/CD', mission: 'incident', source: '.github/workflows/ci.yml',
    code: "needs: [test, airflow, scala, terraform, delta, warehouse, gate, cluster]\nif: github.ref == 'refs/heads/main' && github.event_name != 'pull_request'\nuses: ./.github/workflows/pages.yml",
    en: {
      goal: 'Should this revision go live?',
      concept: 'Continuous integration checks a change before release. Each required job protects a different failure mode. Toggle a failing check and inspect whether the release can proceed.',
      implement: 'The release job waits for seven jobs on the same commit. Only main can deploy. The reusable workflow builds the Pages artifact, deploys it and reads back the revision from the public URL.',
      engineer: 'Keep write permissions on the deployment job. If smoke tests fail, identify the last verified commit, revert the faulty change through review and run the gates again. Compare recovery time with the risk of skipping a check.',
      hint: 'A failing data contract can make an otherwise healthy site misleading.',
      practice: ['The browser test passes and Scala parity fails. What ships?', 'The previous input with new code', 'The passing browser build', 'No new release', 2, 'A single missing dependency blocks the release. Keep the last verified artifact available.'],
      challenge: ['All pull request checks pass. What is the next release step?', 'Review, merge and verify the main commit', 'Deploy the pull request with write access', 'Publish an untested local artifact', 0, 'Review protects the branch. The merged revision needs its own evidence before deployment.'],
    },
    de: {
      goal: 'Soll diese Revision online gehen?',
      concept: 'Continuous Integration prüft eine Änderung vor dem Release. Jeder Pflicht-Job schützt vor einer anderen Art von Fehler. Lass eine Prüfung durchfallen und sieh nach, ob das Release weitergehen darf.',
      implement: 'Der Release-Job wartet auf sieben Jobs desselben Commits. Nur main darf ausrollen. Der wiederverwendbare Workflow baut das Pages-Artefakt, rollt es aus und liest die Revision von der öffentlichen URL zurück.',
      engineer: 'Gib Schreibrechte nur dem Deployment-Job. Schlagen die Smoke-Tests fehl, suche den letzten geprüften Commit, nimm die fehlerhafte Änderung über ein Review zurück und lass alle Prüfungen noch einmal laufen. Wäge die Zeit bis zur Wiederherstellung gegen das Risiko einer übersprungenen Prüfung ab.',
      hint: 'Ein verletzter Datenvertrag kann eine sonst gesunde Seite irreführend machen.',
      practice: ['Der Browsertest besteht, der Abgleich mit Scala schlägt fehl. Was geht online?', 'Die alten Eingabedaten mit neuem Code', 'Der Build, der den Browsertest bestanden hat', 'Kein neues Release', 2, 'Fehlt auch nur eine Voraussetzung, ist das Release gesperrt. Halte das letzte geprüfte Artefakt bereit.'],
      challenge: ['Alle Prüfungen des Pull Requests sind bestanden. Was kommt als Nächstes?', 'Review, Merge und den Commit auf main prüfen', 'Den Pull Request mit Schreibrechten ausrollen', 'Ein ungetestetes lokales Artefakt veröffentlichen', 0, 'Das Review schützt den Branch. Die zusammengeführte Revision braucht vor dem Deployment ihren eigenen Nachweis.'],
    },
    tr: {
      goal: 'Bu sürüm yayımlanmalı mı?',
      concept: 'Sürekli entegrasyon, değişiklikleri yayın öncesinde sınar. Her zorunlu iş farklı bir hata türünü yakalar. Bir kontrolü başarısız duruma getirip yayın kararını incele.',
      implement: 'Yayın işi aynı commit için yedi işi bekler. Yalnızca main yayımlanır. Ortak iş akışı Pages paketini oluşturur, dağıtır ve canlı adresteki sürümü doğrular.',
      engineer: 'Yazma yetkilerini dağıtım işinde tut. Yayın kontrolü başarısız olursa son doğrulanmış commit’i bul, hatalı değişikliği inceleme yoluyla geri al ve testleri tekrarla. Kurtarma süresini kontrol atlama riskiyle karşılaştır.',
      hint: 'Veri sözleşmesi hatası, çalışan bir ekranda yanıltıcı sonuçlar üretebilir.',
      practice: ['Tarayıcı testi geçti, Scala eşleşme testi kaldı. Ne yayımlanır?', 'Eski veriyle yeni kod', 'Tarayıcı testini geçen paket', 'Yeni sürüm yayımlanmaz', 2, 'Bir zorunlu iş bile başarısızsa yayın engellenir. Son doğrulanmış sürümü erişilebilir tut.'],
      challenge: ['Pull request testleri geçti. Sıradaki yayın adımı nedir?', 'İncele, birleştir ve main commit’ini doğrula', 'Pull request’i yazma yetkisiyle yayımla', 'Test edilmemiş yerel paketi yayımla', 0, 'İnceleme dalı korur. Birleştirilmiş sürümün dağıtımdan önce kendi test kanıtı olmalı.'],
    },
  },
  ...topics,
];

lessons.push({
  id: 'capstone', title: 'Failure Lab', mission: 'incident', source: 'pipeline/incident.py',
  code: 'python -m pipeline.incident --workers 2 --routing balanced --policy quarantine --restore committed',
  en: {
    goal: 'Can the team act on this revenue report?',
    concept: 'Join the controls. Validate input, drain the queue, reconcile each sale once and check coverage before releasing the KPI. Inject failures and recover the report.',
    implement: 'Run the local incident command to inspect capacity, packet accounting, durable replay and reconciliation. The browser adds release and governance decisions to the synthetic case.',
    engineer: 'Give the product team a release decision. Identify the missing evidence, its owner and the next safe retry. Explain why a timely but inflated KPI can waste a marketing budget.',
    hint: 'An unknown hour may contain sales. Check the original source before releasing totals.',
    practice: ['The ledger has unique IDs but an hour is missing. What do you show?', 'An estimated total', 'A coverage alert and a withheld KPI', 'Zero sales for that hour', 1, 'Uniqueness and completeness are distinct. Recover the original hour and reconcile again.'],
    challenge: ['A retry restores the hour. What qualifies the result for release?', 'A clean scheduler log', 'A shorter queue', 'Complete coverage, unique IDs and an independent revenue match', 2, 'A successful task alone cannot prove that the business total is correct.'],
  },
  de: {
    goal: 'Kann sich das Team auf diesen Umsatzbericht verlassen?',
    concept: 'Jetzt greifen alle Kontrollen ineinander. Prüfe die Eingabe, leere die Queue, gleiche jeden Verkauf genau einmal ab und kontrolliere die Vollständigkeit, bevor du den KPI freigibst. Baue Fehler ein und stelle den Bericht wieder her.',
    implement: 'Führe die Störung lokal aus und sieh dir Kapazität, Paketzahl, sicheres erneutes Verarbeiten und Abgleich an. Im Browser kommen zu dem synthetischen Fall noch Entscheidungen über Release und Governance dazu.',
    engineer: 'Sag dem Produktteam, ob der Bericht freigegeben ist. Nenne den fehlenden Nachweis, wer dafür zuständig ist und wann ein neuer Versuch sicher ist. Erkläre, wie ein pünktlicher, aber überhöhter KPI ein Marketingbudget verschwenden kann.',
    hint: 'In einer unbekannten Stunde können Verkäufe stecken. Prüfe die Originalquelle, bevor du Summen freigibst.',
    practice: ['Die IDs im Journal sind eindeutig, aber eine Stunde fehlt. Was zeigst du?', 'Eine geschätzte Summe', 'Einen Hinweis auf die Lücke und keinen KPI', 'Null Verkäufe für diese Stunde', 1, 'Eindeutig und vollständig sind zwei verschiedene Dinge. Stelle die Stunde aus dem Original wieder her und gleiche noch einmal ab.'],
    challenge: ['Ein neuer Versuch bringt die Stunde zurück. Wann darf das Ergebnis raus?', 'Bei einem fehlerfreien Scheduler-Log', 'Bei einer kürzeren Queue', 'Bei lückenlosen Daten, eindeutigen IDs und einem unabhängig bestätigten Umsatz', 2, 'Ein erfolgreicher Task allein beweist nicht, dass die Summe fachlich stimmt.'],
  },
  tr: {
    goal: 'Ekip gelir raporuna göre karar verebilir mi?',
    concept: 'Girdiyi doğrula, kuyruğu boşalt, her satışı bir kez say ve KPI yayını öncesi kapsamı denetle. Bir arıza oluştur ve raporu kurtar.',
    implement: 'Kapasite, paket hesabı, kalıcı yeniden işleme ve mutabakat için yerel komutu çalıştır. Tarayıcıdaki örnekte ayrıca yayın ve yönetişim kararları verirsin.',
    engineer: 'Ürün ekibine yayın kararını açıkla. Eksik kanıtı, sorumlusunu ve sonraki güvenli denemeyi belirt. Zamanında gelen fakat şişirilmiş KPI pazarlama bütçesini nasıl etkiler?',
    hint: 'Eksik saatte satış olabilir. Toplamları yayımlamadan önce özgün kaynağı kontrol et.',
    practice: ['İşlem kimlikleri benzersiz ama bir saat eksik. Ne gösterirsin?', 'Tahmini gelir', 'Kapsam uyarısı gösterir, KPI’ı bekletirim', 'O saatte sıfır satış', 1, 'Benzersizlik ve eksiksizlik farklıdır. Özgün saati kurtar ve mutabakatı tekrarla.'],
    challenge: ['Tekrar deneme saati kurtardı. Hangi kanıt yayın için yeterli?', 'Hatasız zamanlayıcı günlüğü', 'Daha kısa kuyruk', 'Tam kapsam, benzersiz kimlikler ve bağımsız gelir eşleşmesi', 2, 'Görevin başarılı olması, iş sonucunun doğruluğunu tek başına kanıtlamaz.'],
  },
});
