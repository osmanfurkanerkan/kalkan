plugins {
    java
    id("org.springframework.boot") version "3.4.2"
    id("io.spring.dependency-management") version "1.1.7"
    // [NEDEN] contracts/proto altındaki .proto dosyalarından derleme sırasında otomatik Java sınıfları üretir.
    id("com.google.protobuf") version "0.9.4"
    jacoco
}

group = "com.kalkan"
version = "0.1.0"

java {
    toolchain {
        languageVersion = JavaLanguageVersion.of(21)
    }
}

repositories {
    mavenCentral()
}

val protobufVersion = "4.29.2"

dependencies {
    implementation("org.springframework.boot:spring-boot-starter-web")
    implementation("org.springframework.boot:spring-boot-starter-jdbc")
    implementation("org.springframework.boot:spring-boot-starter-actuator")
    implementation("org.springframework.kafka:spring-kafka")
    implementation("org.flywaydb:flyway-core")
    implementation("org.flywaydb:flyway-database-postgresql")
    implementation("io.micrometer:micrometer-registry-prometheus")
    implementation("com.google.protobuf:protobuf-java:$protobufVersion")

    runtimeOnly("org.postgresql:postgresql")

    testImplementation("org.springframework.boot:spring-boot-starter-test")
    testImplementation("org.springframework.kafka:spring-kafka-test")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

// [NEDEN] Tek doğru kaynak (single source of truth): Python servisleriyle birebir aynı contracts/proto klasörü.
val protoDir = file("../../contracts/proto")

sourceSets {
    main {
        proto {
            srcDir(protoDir)
        }
    }
}

protobuf {
    protoc {
        artifact = "com.google.protobuf:protoc:$protobufVersion"
    }
}

tasks.withType<Test> {
    useJUnitPlatform()
    finalizedBy(tasks.jacocoTestReport)
}

tasks.jacocoTestReport {
    dependsOn(tasks.test)
    classDirectories.setFrom(
        files(classDirectories.files.map {
            fileTree(it) {
                // Protobuf'un otomatik ürettiği sınıfları kapsama hesabından hariç tutuyoruz
                exclude("kalkan/**", "**/SpectrumQueryApplication.class")
            }
        })
    )
}
