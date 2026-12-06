# Intégration Proton Mail Free (T11)

Vérifié le 29 novembre 2026 sur les pages d’aide officielles de Proton (sources en fin de document). Ces pages n’indiquent pas de date de mise à jour : il faut les revérifier avant toute décision, car les offres changent.

## Conclusion

**Proton Mail Free n’offre aucune intégration utilisable par ContactFlow, et le flux manuel est conservé tel quel.** C’est aussi ce qu’imposent les règles du projet, quel que soit l’abonnement :
- aucun envoi automatisé ni automatisation de navigateur (`AGENTS.md`) ;
- préparation pour un envoi manuel dans le webmail Proton (R08) ;
- limites configurables, sans contournement automatisé (R17).

## Capacités constatées

| Moyen d’intégration | Offre Free | Offres payantes | Source |
|---|---|---|---|
| Proton Mail Bridge (IMAP/SMTP local pour un client de messagerie) | Non disponible | Disponible sur les offres payantes incluant Proton Mail | Pages Bridge et tarifs |
| Jetons SMTP pour applications (« SMTP submission ») | Non disponible : la page la réserve aux offres payantes | Offres payantes, avec une **adresse sur domaine personnalisé** | Page SMTP submission |
| API publique d’envoi | Aucune trouvée | Idem | Absence constatée sur les pages Bridge, SMTP submission, limites d’envoi et tarifs le 29 novembre 2026 ; une absence ne se prouve pas, à revérifier |
| Webmail (envoi manuel) | Oui | Oui | — |

Même avec une offre payante, Bridge ou SMTP permettraient techniquement un envoi par programme. Les règles du projet l’interdisent : y recourir exigerait une décision humaine explicite et une révision de `AGENTS.md` et de `SPEC.md` (R08, R17).

## Limites d’envoi de l’offre Free à respecter manuellement

D’après la page officielle des limites d’envoi :
- **50 e-mails par heure et 150 par jour** ;
- **chaque destinataire compte** : 10 adresses en À, Cc ou **Cci** comptent pour 10 e-mails ;
- les comptes récents peuvent avoir des limites plus basses, et Proton recommande d’éviter les envois en masse et l’usage fréquent de Cci tant que la réputation du compte n’est pas établie ;
- Proton Mail n’est pas conçu pour l’envoi en masse ;
- en cas de dépassement de la limite horaire, il faut attendre une heure ;
- indépendamment de ce dépassement, la protection anti-spam de Proton peut, à sa discrétion, bloquer l’envoi **jusqu’à 48 heures**.

La page ne fixe un maximum de 100 destinataires par message que pour les offres payantes. Pour l’offre Free, la limite horaire de 50 est la contrainte pratique.

## Conséquences pour ContactFlow

- La limite de destinataires par message est configurable de 1 à **50** (R17). Le serveur refuse toute préparation de plus de 50 destinataires, avec un message explicite. C’est un plafond **par message**, aligné sur la limite horaire de l’offre Free : le rythme horaire n’est pas contrôlé, et plusieurs messages de 50 destinataires dans la même heure restent acceptés. Le respecter reste à la charge de l’utilisateur.
- La note affichée à côté de la limite rappelle désormais les plafonds de l’offre Free et indique qu’ils ne garantissent pas la livraison.
- Recommandation d’usage : avec l’offre Free, un message de 50 destinataires au plus par heure et 3 messages par jour au plus, surtout si le compte est récent. Ces plafonds sont des limites, pas des objectifs.
- Aucune modification du flux : la préparation reste manuelle (copie des Cci, de l’objet et du message) et l’envoi est confirmé à la main.

## Décision humaine (29 novembre 2026)

- Le plafond accepté par le serveur est abaissé de 500 à 50 destinataires (`MAX_RECIPIENTS`). La limite reste configurable en dessous de ce plafond.

## Sources

- Limites d’envoi : <https://proton.me/support/email-sending-limits>
- SMTP submission : <https://proton.me/support/smtp-submission>
- Proton Mail Bridge : <https://proton.me/mail/bridge>
- Tarifs Proton Mail : <https://proton.me/mail/pricing>
- Configuration IMAP, SMTP et POP3 : <https://proton.me/support/imap-smtp-and-pop3-setup>
