// What the local server of the labs says. It knows English only, so the twins of its messages stand here.
// They come from lakehouse/runner/, lakehouse/grading.py and workspace_runner/, and {} is a part that changes. A message without a twin stays as it is.
import {every, reason, reporter, t} from './lab-words.js';

export const TWINS = [
  t('The program exited with status {}.', 'Program {} koduyla bitti.'),
  t('The program ended before finishing its output.', 'Program, çıktısını tamamlamadan bitti.'),
  t('The container was killed. Check its memory limit.', 'Kapsayıcı durduruldu. Bellek sınırına bak.'),
  t('The host process stopped before the commit.', 'Sunucu, commit’ten önce durdu.'),
  t('Docker could not complete the run. Check the engine, the pinned Python image and the program log.', 'Docker koşuyu tamamlayamadı. Docker’ın kendisine, sabitlenmiş Python imajına ve programın günlüğüne bak.'),
  t('Local Docker is unavailable.', 'Yerel Docker’a ulaşılamıyor.'),
  t('Local workspace storage is unavailable.', 'Yerel çalışma alanının diskine ulaşılamıyor.'),
  t('Workspace storage failed.', 'Çalışma alanı diske yazamadı.'),
  t("The local workspace could not be opened. Check the runner's terminal output.", 'Yerel çalışma alanı açılamadı. Yerel ortamın terminaldeki çıktısına bak.'),
  t('Install requirements.txt to compare a result with its feed.', 'Sonucu kaynağıyla karşılaştırmak için requirements.txt içindekileri kur.'),
  t('Wait for the active cell or workspace run to finish.', 'Çalışan hücrenin ya da süren koşunun bitmesini bekle.'),
  t('Wait for the active run to finish.', 'Süren koşunun bitmesini bekle.'),
  t('Project {} is busy. Wait for its run or cleanup to finish.', '{} projesi şu an meşgul. Koşusunun ya da temizliğinin bitmesini bekle.'),
  t('A project file is unavailable.', 'Bir proje dosyasına ulaşılamıyor.'),
  t('Choose a listed value for {}.', '{} için listedeki değerlerden birini seç.'),
  t('The server is stopping.', 'Sunucu kapanıyor.'),
  t('Unable to start the Spark container. Check Docker and the local image.', 'Spark kapsayıcısı başlatılamadı. Docker’a ve yerel imaja bak.'),
  t('Spark exited with status {}.', 'Spark {} koduyla bitti.'),
  t('Cell timed out.', 'Hücre süre sınırını aştı.'),
  t('Cell exceeded the output limit.', 'Hücre çıktı sınırını aştı.'),
  t('Enter a cell to run.', 'Önce hücreye bir şey yaz.'),
  t('Enter at most {} bytes of code per cell.', 'Bir hücreye en çok {} baytlık kod yaz.'),
  t('Enter a SQL query of up to {} characters.', 'En çok {} karakterlik bir SQL sorgusu yaz.'),
  t('Use one valid SELECT on events(player, points).', 'events(player, points) üzerinde geçerli tek bir SELECT yaz.'),
  t('Evaluation timed out.', 'Değerlendirme süre sınırını aştı.'),
  t('All three private checks passed.', 'Üç gizli kontrolün üçü de geçti.'),
  t('Check duplicates, non-positive values, aliases and ascending order.', 'Tekrarlara, pozitif olmayan değerlere, sütun adlarına ve artan sıraya bak.'),
  t('Private checks failed. Review positive-point filtering, duplicates, aliases, and player order.', 'Gizli kontroller geçmedi. Pozitif puan filtresine, tekrarlara, sütun adlarına ve oyuncu sırasına bak.'),
];

/** A message in each language. */
export const reported = reporter(TWINS);

/** What a failed check says. The server may explain its error with a second message, and post() in notebook.js keeps that as printed. */
export function explained(error) {
  const said = [reason(error), reported(error.printed ?? '')];
  return every(code => said.map(words => words[code] ?? words.en).filter(Boolean).join('\n'));
}
