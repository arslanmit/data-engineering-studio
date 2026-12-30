// What the local server of the labs says. It knows English only, so the Turkish twins of its messages stand here.
// They come from lakehouse/runner/, lakehouse/grading.py and workspace_runner/, and {} is a part that changes. A message without a twin stays as it is.
import {reason, t} from './lab-words.js';

export const TWINS = {
  'The program exited with status {}.': 'Program {} koduyla bitti.',
  'The program ended before finishing its output.': 'Program, çıktısını tamamlamadan bitti.',
  'The container was killed. Check its memory limit.': 'Kapsayıcı durduruldu. Bellek sınırına bak.',
  'The host process stopped before the commit.': 'Sunucu, commit’ten önce durdu.',
  'Docker could not complete the run. Check the engine, the pinned Python image and the program log.': 'Docker koşuyu tamamlayamadı. Docker’ın kendisine, sabitlenmiş Python imajına ve programın günlüğüne bak.',
  'Local Docker is unavailable.': 'Yerel Docker’a ulaşılamıyor.',
  'Local workspace storage is unavailable.': 'Yerel çalışma alanının diskine ulaşılamıyor.',
  'Workspace storage failed.': 'Çalışma alanı diske yazamadı.',
  "The local workspace could not be opened. Check the runner's terminal output.": 'Yerel çalışma alanı açılamadı. Yerel ortamın terminaldeki çıktısına bak.',
  'Install requirements.txt to compare a result with its feed.': 'Sonucu kaynağıyla karşılaştırmak için requirements.txt içindekileri kur.',
  'Wait for the active cell or workspace run to finish.': 'Çalışan hücrenin ya da süren koşunun bitmesini bekle.',
  'Wait for the active run to finish.': 'Süren koşunun bitmesini bekle.',
  'Project {} is busy. Wait for its run or cleanup to finish.': '{} projesi şu an meşgul. Koşusunun ya da temizliğinin bitmesini bekle.',
  'A project file is unavailable.': 'Bir proje dosyasına ulaşılamıyor.',
  'Choose a listed value for {}.': '{} için listedeki değerlerden birini seç.',
  'The server is stopping.': 'Sunucu kapanıyor.',
  'Unable to start the Spark container. Check Docker and the local image.': 'Spark kapsayıcısı başlatılamadı. Docker’a ve yerel imaja bak.',
  'Spark exited with status {}.': 'Spark {} koduyla bitti.',
  'Cell timed out.': 'Hücre süre sınırını aştı.',
  'Cell exceeded the output limit.': 'Hücre çıktı sınırını aştı.',
  'Enter a cell to run.': 'Önce hücreye bir şey yaz.',
  'Enter at most {} bytes of code per cell.': 'Bir hücreye en çok {} baytlık kod yaz.',
  'Enter a SQL query of up to {} characters.': 'En çok {} karakterlik bir SQL sorgusu yaz.',
  'Use one valid SELECT on events(player, points).': 'events(player, points) üzerinde geçerli tek bir SELECT yaz.',
  'Evaluation timed out.': 'Değerlendirme süre sınırını aştı.',
  'All three private checks passed.': 'Üç gizli kontrolün üçü de geçti.',
  'Check duplicates, non-positive values, aliases and ascending order.': 'Tekrarlara, pozitif olmayan değerlere, sütun adlarına ve artan sıraya bak.',
  'Private checks failed. Review positive-point filtering, duplicates, aliases, and player order.': 'Gizli kontroller geçmedi. Pozitif puan filtresine, tekrarlara, sütun adlarına ve oyuncu sırasına bak.',
};
const patterns = Object.entries(TWINS).map(([english, turkish]) => [RegExp(`^${english.replace(/[.()]/g, '\\$&').replaceAll('{}', '(.+)')}$`), turkish]);

/** A message in both languages, as {en, tr}. */
export function reported(message) {
  for (const [pattern, turkish] of patterns) {
    const parts = pattern.exec(message)?.slice(1);
    if (parts) return t(message, turkish.replaceAll('{}', () => parts.shift()));
  }
  return t(message, message);
}

/** What a failed check says. The server may explain its error with a second message, and post() in notebook.js keeps that as printed. */
export function explained(error) {
  const said = [reason(error), reported(error.printed ?? '')];
  return t(...['en', 'tr'].map(language => said.map(words => words[language]).filter(Boolean).join('\n')));
}
