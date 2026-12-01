# ranobehub
Parser module for [Melon](https://github.com/otaku-melons/melon) management system that provides support of [RanobeHub](https://ranobehub.org) source.

## Collections
Table of available keys for `melon collect` command.
| Key | Available | Description |
|---|---|---|
| **&#x2011;&#x2011;period** | ❌ | Number of hours until the current moment, which constitutes the data parsing period. |
| **&#x2011;&#x2011;filters** | ❌ | Filtering query string. |
| **&#x2011;&#x2011;pages** | ❌ | Number of requested catalog pages. |

## Custom settings
Parser settings can be changed by editing file `ranobehub.json` in parser configuration directory.
```JSON
"rh_session": ""
```
Token for RanobeHub session. Need to access to paid chapters.
___
```JSON
"check_for_ai": true
```
Add `is_ai` extra field to chapters.