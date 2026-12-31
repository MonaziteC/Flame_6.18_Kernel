# Reproduce metadata-only DEX query
JDK 17, Google D8 8.9.35. Source uses reflection; no platform APK/SDK or runtime permissions are bundled.
    mkdir -p classes dex deps
    javac -source 8 -target 8 -d classes src/org/flame/query/Main.java
    curl -fL https://storage.googleapis.com/r8-releases/raw/8.9.35/r8.jar -o deps/r8.jar
    echo 'e93ac1c06e99ae5dbdcc835bd97bae406f2b4140be3daa523ef71e5a548927fc  deps/r8.jar'|sha256sum -c -
    java -cp deps/r8.jar com.android.tools.r8.D8 --release --min-api 29 --output dex $(find classes -name '*.class')
    python3 -c 'import zipfile,pathlib; i=zipfile.ZipInfo("classes.dex",(2026,1,1,0,0,0)); i.external_attr=25165824; z=zipfile.ZipFile("query.jar","w"); z.writestr(i,pathlib.Path("dex/classes.dex").read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=6); z.close()'

Package only dex/classes.dex as classes.dex within query.jar. Exact local replay matched the released JAR. Run `javac -cp classes -d fixture-classes $(find fixture-src -name '*.java')`, `java -cp classes:fixture-classes org.flame.query.Main`, and `python3 test_query.py` for synthetic regression. Verify the released SHA pins in SHA256SUMS before running the host script. Synthetic fixture and subprocess mock passed; actual phone result pending. The user device receives only the small query JAR and Windows wrapper, not the compiler.
