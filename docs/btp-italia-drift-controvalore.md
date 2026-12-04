# BTP Italia: controvalore = nominale × coefficiente × prezzo

## Il problema

Nel portafoglio il **BTP Italia 1,60% 22.11.2028** (ISIN IT0005517187) mostra un controvalore che non coincide con il prodotto quantità × prezzo:

| Voce                                 | Valore          |
| ------------------------------------ | --------------- |
| Quantità (nominale)                  | 20.000          |
| Prezzo corrente                      | 100,78          |
| Valore atteso: 20.000 × 100,78 / 100 | 20.156,00 €     |
| Controvalore mostrato dal broker     | **20.211,43 €** |
| Differenza                           | +55,43 €        |

## La spiegazione: il coefficiente di indicizzazione

Il BTP Italia è indicizzato all'inflazione italiana (indice FOI Istat senza tabacchi). La rivalutazione del capitale **non si accumula nel nominale**: viene pagata in contanti ogni sei mesi, insieme alla cedola. Per questo:

- a ogni data di cedola (22 maggio e 22 novembre) il coefficiente **riparte da 1,0000**;
- nei giorni successivi il MEF pubblica ogni giorno un **coefficiente di indicizzazione** che cresce con l'inflazione maturata nel semestre in corso (calcolata sul FOI con alcuni mesi di ritardo);
- quella rivalutazione già maturata appartiene a chi detiene il titolo e verrà pagata con la cedola successiva.

Il broker quindi non valorizza la posizione come quantità × prezzo, ma così:

$$\text{Controvalore} = \text{nominale} \times \text{coefficiente di indicizzazione del giorno} \times \frac{\text{prezzo}}{100}$$

## Il caso specifico (dicembre 2026)

Il 23 novembre 2026 è stata pagata la cedola del 3,5992% lordo, che includeva il recupero del 2,777% di inflazione del semestre maggio–novembre. Il coefficiente è così ripartito da 1,0000 il 22 novembre 2026 e all'inizio di dicembre vale circa **1,00275** (+0,27% di inflazione maturata nel nuovo semestre, che corre fino al 22 maggio 2027).

Il calcolo del broker:

| Passaggio | Calcolo | Risultato |
| --- | --- | --- |
| Valore a prezzo pulito | 20.000 × 100,78 / 100 | 20.156,00 € |
| Rivalutazione maturata | 20.000 × 0,00275 | +55,00 € |
| Controvalore | 20.000 × 1,00275 × 100,78 / 100 | **20.211,4 €** |

I 55,43 € in più sono quindi la **rivalutazione del capitale già maturata dal 22 novembre 2026**, non un errore e non la cedola corridoi (che dopo soli ~12 giorni dal pagamento vale solo ~10,60 €).

## Cosa aspettarsi nel tempo

- Il controvalore **cresce un po' ogni giorno** con l'avanzare del coefficiente, anche se il prezzo resta fermo.
- Il 22 maggio 2027 (pagamento il 24, essendo sabato) la cedola stacca interessi reali (0,80% sul capitale rivalutato) e la rivalutazione del semestre; il coefficiente **riparte da 1** e il controvalore scende di conseguenza.
- A scadenza (22 novembre 2028) il titolo rimborsa 100 per ogni 100 di nominale: l'inflazione è già stata restituita semestre per semestre. Chi lo detiene dall'emissione (ISIN IT0005517187, "prima fase") riceve inoltre il premio di fedeltà dello 0,8%.

## Dove verificare

- **MEF, "Coefficienti di indicizzazione BTP Italia 22.11.2028"**: file mensile con il coefficiente di ogni giorno del semestre in corso.
- **Banca d'Italia, "Interessi BTP indicizzati"**: importi di cedole e rivalutazioni pagate, per taglio da 1.000 €.

> Nota: il BTP€i funziona in modo opposto: accumula l'inflazione nel capitale (coefficiente sempre crescente fino a scadenza) e la paga tutta alla fine, con cedole calcolate sul capitale rivalutato.