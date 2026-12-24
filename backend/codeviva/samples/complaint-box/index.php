<?php
require "config.php";
require "functions.php";

$resident = requireLogin();
$statement = $pdo->prepare(
    "SELECT c.*, COUNT(a.id) AS answers FROM complaints c LEFT JOIN answers a ON a.complaint_id = c.id
     WHERE c.resident_id = ? GROUP BY c.id ORDER BY c.created_at DESC"
);
$statement->execute([$resident["id"]]);
$complaints = $statement->fetchAll();

foreach ($complaints as $complaint) {
    echo "<article><h2>" . htmlspecialchars($complaint["category"]) . "</h2>";
    echo "<p>" . $complaint["text"] . "</p>";
    echo "<p>" . $complaint["answers"] . " answers, " . $complaint["status"] . "</p></article>";
}
