## Validator

[Text from the IHTC 2024 website](https://ihtc2024.github.io/)
The validator that certifies the quality of a given solution is provided as a C++ source code and should be compiled using, for example, the GNU compiler g++. The compilation requires that file json.hpp (available here) is in the path. The validator receives as command line parameters the instance and the solution files, as shown in the following example:

```sh
./IHTP_Validator.exe toy.json sol-toy.json
```

To get additional details on constraint violations and individual objectives, the keyword ```verbose``` can be added as a third parameter.

