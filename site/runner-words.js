// What the local server of the labs says. It knows English only, so the twins of its messages stand here.
// They come from lakehouse/runner/, lakehouse/grading.py, workspace_runner/ and cluster/, and {} is a part that changes. A message without a twin stays as it is.
import {every, reason, reporter, t} from './lab-words.js';

export const TWINS = [
  t('The program exited with status {}.', 'Das Programm endete mit Status {}.', 'Program {} koduyla bitti.'),
  t('The program ended before finishing its output.', 'Das Programm endete, bevor seine Ausgabe vollständig war.', 'Program, çıktısını tamamlamadan bitti.'),
  t('The container was killed. Check its memory limit.', 'Der Container wurde hart gestoppt. Prüfe sein Speicherlimit.', 'Kapsayıcı durduruldu. Bellek sınırına bak.'),
  t('The host process stopped before the commit.', 'Der Host-Prozess stoppte vor dem Commit.', 'Sunucu, commit’ten önce durdu.'),
  t('Docker could not complete the run. Check the engine, the pinned Python image and the program log.', 'Docker konnte den Lauf nicht abschließen. Prüfe Docker selbst, das festgelegte Python-Image und das Log des Programms.', 'Docker koşuyu tamamlayamadı. Docker’ın kendisine, sabitlenmiş Python imajına ve programın günlüğüne bak.'),
  t('Local Docker is unavailable.', 'Das lokale Docker ist nicht erreichbar.', 'Yerel Docker’a ulaşılamıyor.'),
  t('Local workspace storage is unavailable.', 'Der Speicher des lokalen Workspace ist nicht erreichbar.', 'Yerel çalışma alanının diskine ulaşılamıyor.'),
  t('Workspace storage failed.', 'Der Speicher des Workspace hat versagt.', 'Çalışma alanı diske yazamadı.'),
  t("The local workspace could not be opened. Check the runner's terminal output.", 'Der lokale Workspace ließ sich nicht öffnen. Sieh dir die Ausgabe des Runners im Terminal an.', 'Yerel çalışma alanı açılamadı. Yerel ortamın terminaldeki çıktısına bak.'),
  t('Install requirements.txt to compare a result with its feed.', 'Installiere requirements.txt, um ein Ergebnis mit seinem Feed zu vergleichen.', 'Sonucu kaynağıyla karşılaştırmak için requirements.txt içindekileri kur.'),
  t('Wait for the active cell or workspace run to finish.', 'Warte, bis die aktive Zelle oder der Lauf im Workspace fertig ist.', 'Çalışan hücrenin ya da süren koşunun bitmesini bekle.'),
  t('Wait for the active run to finish.', 'Warte, bis der aktive Lauf fertig ist.', 'Süren koşunun bitmesini bekle.'),
  t('Project {} is busy. Wait for its run or cleanup to finish.', 'Das Projekt {} ist beschäftigt. Warte, bis sein Lauf oder das Aufräumen fertig ist.', '{} projesi şu an meşgul. Koşusunun ya da temizliğinin bitmesini bekle.'),
  t('A project file is unavailable.', 'Eine Projektdatei ist nicht verfügbar.', 'Bir proje dosyasına ulaşılamıyor.'),
  t('Choose a listed value for {}.', 'Wähle für {} einen Wert aus der Liste.', '{} için listedeki değerlerden birini seç.'),
  t('The server is stopping.', 'Der Server wird gerade beendet.', 'Sunucu kapanıyor.'),
  t('Unable to start the Spark container. Check Docker and the local image.', 'Der Spark-Container ließ sich nicht starten. Prüfe Docker und das lokale Image.', 'Spark kapsayıcısı başlatılamadı. Docker’a ve yerel imaja bak.'),
  t('Spark exited with status {}.', 'Spark endete mit Status {}.', 'Spark {} koduyla bitti.'),
  t('Cell timed out.', 'Die Zelle hat das Zeitlimit überschritten.', 'Hücre süre sınırını aştı.'),
  t('Cell exceeded the output limit.', 'Die Zelle hat das Limit für die Ausgabe überschritten.', 'Hücre çıktı sınırını aştı.'),
  t('Enter a cell to run.', 'Schreib zuerst etwas in die Zelle.', 'Önce hücreye bir şey yaz.'),
  t('Enter at most {} bytes of code per cell.', 'Schreib höchstens {} Byte Code in eine Zelle.', 'Bir hücreye en çok {} baytlık kod yaz.'),
  t('Enter a SQL query of up to {} characters.', 'Schreib eine SQL-Abfrage mit höchstens {} Zeichen.', 'En çok {} karakterlik bir SQL sorgusu yaz.'),
  t('Use one valid SELECT on events(player, points).', 'Schreib genau ein gültiges SELECT auf events(player, points).', 'events(player, points) üzerinde geçerli tek bir SELECT yaz.'),
  t('Evaluation timed out.', 'Die Auswertung hat das Zeitlimit überschritten.', 'Değerlendirme süre sınırını aştı.'),
  t('All three private checks passed.', 'Alle drei verdeckten Prüfungen sind bestanden.', 'Üç gizli kontrolün üçü de geçti.'),
  t('Check duplicates, non-positive values, aliases and ascending order.', 'Prüfe Duplikate, nicht positive Werte, Aliasse und die aufsteigende Reihenfolge.', 'Tekrarlara, pozitif olmayan değerlere, sütun adlarına ve artan sıraya bak.'),
  t('Private checks failed. Review positive-point filtering, duplicates, aliases, and player order.', 'Verdeckte Prüfungen sind fehlgeschlagen. Sieh dir den Filter auf positive Punkte, Duplikate, Aliasse und die Reihenfolge der Spieler an.', 'Gizli kontroller geçmedi. Pozitif puan filtresine, tekrarlara, sütun adlarına ve oyuncu sırasına bak.'),
  t('Send the project and the exercise parameters.', 'Schick das Projekt und die Parameter der Übung.', 'Projeyi ve alıştırmanın parametrelerini gönder.'),
  t('Docker is not running, or an image is missing. Get it with: {}', 'Docker läuft nicht, oder ein Image fehlt. Du bekommst es mit: {}', 'Docker çalışmıyor ya da bir imaj eksik. Şu komutla alabilirsin: {}'),
  t('Docker is not running.', 'Docker läuft nicht.', 'Docker çalışmıyor.'),
  t('Only timeout_seconds can change here. The other limits of the worker stand in rewards/main.tf.', 'Hier lässt sich nur timeout_seconds ändern. Die anderen Grenzen des Workers stehen in rewards/main.tf.', 'Burada yalnızca timeout_seconds değişebilir. İşleyicinin öteki sınırları rewards/main.tf dosyasında.'),
  t('The story cannot use the changed project. {}: {}', 'Mit dem geänderten Projekt lässt sich die Geschichte nicht spielen. {}: {}', 'Hikâye, değiştirilmiş projeyle oynatılamıyor. {}: {}'),
  t('The cluster did not get ready.', 'Der Cluster wurde nicht bereit.', 'Küme hazır olmadı.'),
  t('The cluster did not come to rest.', 'Der Cluster kam nicht zur Ruhe.', 'Küme bir türlü durulmadı.'),
  t('The workers did not come to rest.', 'Die Worker kamen nicht zur Ruhe.', 'İşleyiciler bir türlü durulmadı.'),
  t('The worker did not come back.', 'Der Worker kam nicht zurück.', 'İşleyici geri gelmedi.'),
  t('Docker did not answer in time: docker {}', 'Docker hat nicht rechtzeitig geantwortet: docker {}', 'Docker zamanında yanıt vermedi: docker {}'),
  t('docker {} failed: {}', 'docker {} ist fehlgeschlagen: {}', 'docker {} başarısız oldu: {}'),
];

/** A message in each language. */
export const reported = reporter(TWINS);

/** What a failed check says. The server may explain its error with a second message, and post() in notebook.js keeps that as printed. */
export function explained(error) {
  const said = [reason(error), reported(error.printed ?? '')];
  return every(code => said.map(words => words[code] ?? words.en).filter(Boolean).join('\n'));
}
