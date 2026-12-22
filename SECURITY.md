# Bezpieczeństwo

Poprawki dostaje tylko najnowsza wersja.

Luki zgłaszaj prywatnie: zakładka **Security** tego repozytorium → **Report a vulnerability**. Nie otwieraj publicznego zgłoszenia. Podaj wersję (menu boczne lub `/api/status`), sposób odtworzenia i dostęp, jakiego potrzebuje atakujący.

## Zalecenia

- Udostępniaj Napisync tylko w sieci lokalnej, przez VPN albo reverse proxy z HTTPS.
- Za proxy ustaw `FORWARDED_ALLOW_IPS` na adres proxy. Bez tego limit logowań widzi jeden adres dla wszystkich.
- Nie wyłączaj logowania. Tryb *External* jest tylko dla proxy, które samo sprawdza użytkownika.
- Klucz API i token webhooka traktuj jak hasła.
