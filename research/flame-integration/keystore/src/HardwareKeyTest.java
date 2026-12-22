// SPDX-License-Identifier: Apache-2.0
package org.flame.hardwarekeytest;

import static org.junit.Assert.*;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyInfo;
import android.security.keystore.KeyProperties;
import java.security.KeyFactory;
import java.security.KeyPairGenerator;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.SecureRandom;
import java.security.Signature;
import java.security.spec.ECGenParameterSpec;
import java.util.UUID;
import org.junit.Test;

public final class HardwareKeyTest {
    @Test public void trustedEnvironment() throws Exception {
        exercise(false, KeyProperties.SECURITY_LEVEL_TRUSTED_ENVIRONMENT);
    }

    @Test public void strongBox() throws Exception {
        exercise(true, KeyProperties.SECURITY_LEVEL_STRONGBOX);
    }

    private void exercise(boolean strongBox, int expected) throws Exception {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        String alias = "flame-test-" + UUID.randomUUID();
        assertFalse(ks.containsAlias(alias));
        try {
            KeyPairGenerator generator = KeyPairGenerator.getInstance(
                    KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore");
            generator.initialize(new KeyGenParameterSpec.Builder(alias,
                    KeyProperties.PURPOSE_SIGN | KeyProperties.PURPOSE_VERIFY)
                    .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
                    .setDigests(KeyProperties.DIGEST_SHA256)
                    .setIsStrongBoxBacked(strongBox).build());
            generator.generateKeyPair();
            PrivateKey key = (PrivateKey) ks.getKey(alias, null);
            assertNotNull(key);
            KeyInfo info = KeyFactory.getInstance(key.getAlgorithm(), "AndroidKeyStore")
                    .getKeySpec(key, KeyInfo.class);
            assertEquals(expected, info.getSecurityLevel());
            byte[] challenge = new byte[32];
            new SecureRandom().nextBytes(challenge);
            Signature sig = Signature.getInstance("SHA256withECDSA");
            sig.initSign(key);
            sig.update(challenge);
            byte[] signed = sig.sign();
            Signature verifier = Signature.getInstance("SHA256withECDSA");
            verifier.initVerify(ks.getCertificate(alias).getPublicKey());
            verifier.update(challenge);
            assertTrue(verifier.verify(signed));
        } finally {
            if (ks.containsAlias(alias)) ks.deleteEntry(alias);
            assertFalse(ks.containsAlias(alias));
            assertNull(ks.getKey(alias, null));
        }
    }
}
