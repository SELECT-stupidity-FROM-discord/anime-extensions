// Adds `nanoJar` to every extension module: its compiled classes plus the runtime dependencies the host doesn't provide.
val hostProvides = listOf(
    "kotlin-stdlib", "kotlinx-coroutines", "kotlinx-serialization", "okhttp", "okio", "jsoup", "json", "injekt",
    "rxjava", "rhino", "imageio-webp", "quickjs", "nanohttpd",
)

allprojects {
    plugins.withId("com.android.application") {
        afterEvaluate {
            val dependencyJars = configurations.getByName("releaseRuntimeClasspath").incoming.artifactView {
                lenient(true)
                attributes.attribute(Attribute.of("artifactType", String::class.java), "android-classes-jar")
                componentFilter { id ->
                    id is org.gradle.api.artifacts.component.ProjectComponentIdentifier ||
                        (id is org.gradle.api.artifacts.component.ModuleComponentIdentifier && hostProvides.none { id.module.startsWith(it) })
                }
            }.files
            tasks.register<Jar>("nanoJar") {
                dependsOn("compileReleaseKotlin", "compileReleaseJavaWithJavac", "generateReleaseRFile", "generateExtensionManifest", "generateSourceInfo", dependencyJars)
                archiveFileName.set("extension.jar")
                destinationDirectory.set(layout.buildDirectory.dir("nano"))
                duplicatesStrategy = DuplicatesStrategy.EXCLUDE
                from(layout.buildDirectory.dir("intermediates/built_in_kotlinc/release/compileReleaseKotlin/classes"))
                from(layout.buildDirectory.dir("intermediates/javac/release/compileReleaseJavaWithJavac/classes"))
                from(layout.buildDirectory.file("intermediates/compile_r_class_jar/release/generateReleaseRFile/R.jar").map { zipTree(it) })
                from(dependencyJars.elements.map { files -> files.map { zipTree(it.asFile) } })
                exclude("META-INF/*.SF", "META-INF/*.RSA", "META-INF/*.DSA", "module-info.class")
            }
        }
    }
}
