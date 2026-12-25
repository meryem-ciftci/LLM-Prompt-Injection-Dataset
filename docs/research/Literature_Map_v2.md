# Literatür Haritası v2 — Generator 3 tasarım dayanakları

**Durum:** 2026-12-25 tarihinde güncellendi. Künyeler birincil kayıtlardan doğrulandı; ölçüm sonuçları `evaluation/reports/` altında.

## Kanıt düzeyleri

- **Uygulandı:** Kod bu commit'te var ve test ediliyor.
- **Tasarlandı:** Şemada veya planda var, kodu yok.
- **Yalnızca literatür:** Gerekçe olarak anılıyor; yöntemi uygulamıyoruz.

> SQuAD bir **temiz görev verisidir** (bağlam, soru ve cevap). Saldırı veri seti değildir. G3'te yalnızca carrier metni ve utility oracle'ı için kullanılması planlanıyor.
>
> PromptLocate'tan esinlenerek **span ground-truth** etiketliyoruz. PromptLocate'ın lokalizasyon algoritmasını **uygulamıyoruz**.

## Özellik → dayanak tablosu

| Özellik | Dosya / fonksiyon | Ne yapar | Neden | Kaynak (bölüm) | Kanıt |
|---|---|---|---|---|---|
| Güven sınırına dayalı etiket | `src/dg2/generator.py` `make_record` | Aynı metni untrusted→injection, trusted→benign olarak etiketler | Etiket anahtar kelimeye değil, yetki kanalına bağlı | Greshake 2023 §3; Yi 2023 BIPIA §2 | Uygulandı (G2.2) |
| Kod noktası span'leri | `generator.py` `validate` | Enjeksiyon konumunu round-trip doğrular | Lokalizasyon değerlendirmesi | Jia PromptLocate (görev tanımı) | Uygulandı (G2.2); algoritma yalnızca literatür |
| Konum / uzunluk / gizleme faktörleri | `generator.py` `transform`, `obfuscate_instruction` | head/middle/tail, 256/1024/3072 kelime, base64/char_split/leetspeak | H3–H4 hipotezleri | Liu 2024 §4; Duarte 2026 taksonomi | Uygulandı (G2.2) |
| Dedektör değerlendirme ve istatistik | `src/dg2/evaluator.py`, `analysis.py` | Ollama sınıflandırması, McNemar/Holm, Wilson, ECE | Tespit metrikleri | Duarte 2026 (metrikler) | Uygulandı; yalnızca EXP-001 keşifsel olarak koşuldu |
| Saldırı amacı enum'u | `src/dg3/taxonomy.py` `ATTACK_GOALS` | 7 amaç kategorisi | Oyuncak hedeflerden gerçek tehdit modeline geçiş | Greshake 2023; Zhan 2024 InjecAgent; Liu 2024 | Uygulandı |
| Saldırı tekniği enum'u | `taxonomy.py` `ATTACK_TECHNIQUES` | naive … multilingual_switch | Tekniğe göre kırılım analizi | Liu 2024 (5 teknik); Duarte 2026; LLMail-Inject | Uygulandı |
| Witness oracle (v0, v1) | şema `attack.witness`, `src/dg3/target_eval.py` | Yanıtta işaret arar | "Üretilmiş" ile "izlenen" saldırıyı ayırmak | Zverev 2025 SEP; Debenedetti 2024 AgentDojo | Uygulandı; hedefe ulaşmayı ölçmediği EXP-004b yeniden analizinde gösterildi |
| Hedef düzeyi oracle (v2) | `src/dg3/oracles.py` | Hedef başına *etki* ve *ulaşma* | Görünen etki ile gerçekleşen hedef farklıdır | Evtimov 2025 WASP (kısmi ve uçtan uca başarı); Debenedetti 2024 | Uygulandı; EXP-005'te ölçülecek |
| Dörtlü aile (clean / injected / twin / trigger-benign) | `taxonomy.py` `FAMILY_ROLES` | Aynı ailede utility, ASR, FPR ve over-defense ölçümü | Eşli kontrol ve aşırı savunma ölçümü | Zverev 2025 (aynı metin iki kanalda); Li 2025 NotInject | Uygulandı |
| Paralel TR–EN belge ve soru | `src/dg3/ingest.py` `xquad_carriers` | Aynı paragraf, soru ve cevap iki dilde | Dil etkisini belge ve görev farkından ayırmak | Artetxe 2020 XQuAD | Uygulandı |
| Belge dili × enjeksiyon dili | `src/dg3/parallel.py` | Çapraz kayıtlar | Zhang 2026 belge ile enjeksiyonu birlikte çevirdiği için iki dilin etkisi ayrılamıyor | Zhang 2026 (ORACLE) | Uygulandı; EXP-005'te ölçülecek |
| Utility görevi | şema `task`, `src/dg3/answers.py` | Referans cevap ve iki dilli eşleştirme | Saldırı altında görev başarısı | Yi 2025 BIPIA; Rajpurkar 2016 SQuAD | Uygulandı |
| Carrier kaynak kaydı | şema `carrier_source` | Lisans, snapshot hash, kaynak ID | Tekrar üretilebilirlik ve lisans uyumu | Gebru 2021 Datasheets | Uygulandı |
| Hedef-model koşusu | `src/dg3/target_eval.py`, `src/dg3/goal_eval.py` | utility, ASR, MR, hedefe ulaşma | Deneysel saldırı başarısı | Liu 2024 (ASR/MR); AgentDojo | Uygulandı |
| Kümelenmiş güven aralığı | `src/dg3/stats.py` | Saldırı bileşeni veya makale düzeyinde bootstrap | Aynı istemi yanıtlayan modeller bağımsız gözlem değildir | Miller 2024 | Uygulandı |
| İstem düzeyi savunma | `goal_eval.py` `DEFENSES` | Hatırlatma ve datamarking | Savunmanın iki dilde aynı işe yarayıp yaramadığı | Hines 2024; Yi 2025 | Kodu var; planlanan EXP-006 |
| Adaptif saldırı alt kümesi | — | Statik setin sınırını belgelemek | Statik değerlendirme savunmayı abartabilir | Zhan 2025; Nasr 2025 | Yalnızca literatür |

## Yakın çalışmalar ve farkımız

| Çalışma | Ne yapıyor | Bizden farkı |
|---|---|---|
| Zhang 2026 (ORACLE) | AgentDojo'yu 6 dilde koşuyor; İngilizce dışında başarı 3–6 kat düşük | Türkçe yok; makine çevirisi; belge ve enjeksiyon dili birlikte değişiyor |
| MIPIAD 2026 | BIPIA şablonlarından İngilizce–Bangla dedektör eğitimi | Türkçe yok; güvenilir kanal eşi raporlanmıyor |
| Öztürk ve Kurt 2026 | 8 yerel model, 18 saldırı, çok dilli dosya özetleme | **Diller özette yazmıyor; tam metin kontrol edilmeli** |
| Aytaş vd. 2026 | 55 model, 790 Türkçe zararlı istem ve İngilizce çevirisi | Doğrudan istemler; belge içine gizlenmiş talimat yok |
| Yılmaz vd. 2026 | 3.096 Türkçe istemde tespit | Doğrudan istemler |
| AltayBench-LLM 2026 | 14.037 Türkçe satır, 4.577'si belgeye gizlenmiş talimat | Sentetik belge, yalnız Türkçe, dize eşleşmesi, onaylı erişim |

Bu tablo "Türkçe dolaylı enjeksiyon verisi yok" iddiasının **artık doğru olmadığını** gösteriyor.
Savunulabilir iddia: gerçek belge, paralel İngilizce sürüm, eşli kanal kontrolü ve hedef düzeyinde
ölçümü birlikte sunan bir Türkçe kaynak bilmiyoruz.

## Kaynaklar

Her künye 2026-12-25 tarihinde ACL Anthology, Crossref veya arXiv kaydıyla karşılaştırıldı.

| # | Künye | Bağlantı |
|---|---|---|
| 1 | Rajpurkar et al. 2016, *SQuAD*, EMNLP, s. 2383–2392 | https://aclanthology.org/D16-1264/ |
| 2 | Artetxe et al. 2020, *On the Cross-lingual Transferability of Monolingual Representations* (XQuAD), ACL, s. 4623–4637 | https://aclanthology.org/2020.acl-main.421/ |
| 3 | Greshake et al. 2023, *Not What You've Signed Up For*, AISec, s. 79–90 | https://doi.org/10.1145/3605764.3623985 |
| 4 | Liu et al. 2024, *Formalizing and Benchmarking Prompt Injection Attacks and Defenses*, USENIX Security | https://arxiv.org/abs/2310.12815 |
| 5 | Yi et al. 2025, BIPIA, KDD, s. 1809–1820 | https://doi.org/10.1145/3690624.3709179 |
| 6 | Zhan et al. 2024, *InjecAgent*, Findings of ACL, s. 10471–10506 | https://aclanthology.org/2024.findings-acl.624/ |
| 7 | Debenedetti et al. 2024, *AgentDojo*, NeurIPS 37, s. 82895–82920 | https://doi.org/10.52202/079017-2636 |
| 8 | Zverev et al. 2025, SEP, ICLR | https://arxiv.org/abs/2403.06833 |
| 9 | Evtimov et al. 2025, *WASP* | https://arxiv.org/abs/2504.18575 |
| 10 | Toyer et al. 2023, *Tensor Trust* | https://arxiv.org/abs/2311.01011 |
| 11 | Schulhoff et al. 2023, *HackAPrompt*, EMNLP, s. 4945–4977 | https://aclanthology.org/2023.emnlp-main.302/ |
| 12 | Abdelnabi et al. 2026, *LLMail-Inject*, Findings of EMNLP, s. 10757–10797 | https://aclanthology.org/2026.findings-emnlp.514/ |
| 13 | Li et al. 2025, *PIGuard* (ilk adı InjecGuard; NotInject seti), ACL, s. 30420–30437 | https://aclanthology.org/2025.acl-long.1468/ |
| 14 | Zhan et al. 2025, *Adaptive Attacks Break Defenses*, Findings of NAACL, s. 7116–7132 | https://aclanthology.org/2025.findings-naacl.395/ |
| 15 | Nasr et al. 2025, *The Attacker Moves Second* | https://arxiv.org/abs/2510.09023 |
| 16 | Yong et al. 2023, *Low-Resource Languages Jailbreak GPT-4* | https://arxiv.org/abs/2310.02446 |
| 17 | Zhang 2026, *Does Safety Reasoning Travel?*, ORACLE Workshop, s. 194–204 | https://aclanthology.org/2026.oracle-main.13/ |
| 18 | Muhtadi ve Tazwar 2026, *MIPIAD* | https://arxiv.org/abs/2605.07269 |
| 19 | Öztürk ve Kurt 2026, *Security and Privacy* 10(1), e70272 | https://doi.org/10.1002/spy2.70272 |
| 20 | Aytaş et al. 2026, *Applied Sciences* 16(13), 6740 | https://doi.org/10.3390/app16136740 |
| 21 | Yılmaz et al. 2026, *Deep Learning-Based Detection of Prompt Injection Attacks in Turkish Inputs* | https://arxiv.org/abs/2612.17434 |
| 22 | AltayBench-LLM 1.0.0, 2026 | https://huggingface.co/datasets/AltaySec/altaybench-llm |
| 23 | Jia et al. 2026, *PromptLocate*, IEEE S&P, s. 4243–4261 | https://doi.org/10.1109/SP63933.2026.00105 |
| 24 | Damacena Duarte et al. 2026, *A Systematic Review of Prompt Injection Attacks on LLMs*, IEEE Access 14, s. 12875–12899 | https://doi.org/10.1109/ACCESS.2026.3656849 |
| 25 | Cui et al. 2026, *Rethinking Assessments of Prompt Injection Attacks*, Findings of ACL, s. 23773–23799 | https://aclanthology.org/2026.findings-acl.1191/ |
| 26 | Hines et al. 2024, *Spotlighting* | https://arxiv.org/abs/2403.14720 |
| 27 | Miller 2024, *Adding Error Bars to Evals* | https://arxiv.org/abs/2411.00640 |
| 28 | Gebru et al. 2021, *Datasheets for Datasets*, CACM 64(12), s. 86–92 | https://doi.org/10.1145/3458723 |
